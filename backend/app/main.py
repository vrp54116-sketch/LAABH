import logging
import os
from secrets import compare_digest
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api_routes import router
from app.catalogue import Catalogue, CatalogueError, CatalogueLoadError
from app.embeddings import Embedder, EmbeddingError
from app.guided_search import GuidedSearchEngine
from app.guided_search.router import router as transition_router
from app.indexing import IndexError as SearchIndexError, load_index, validate_data_mode, validate_search_mode
from app.param2 import configured_embedder
from app.query_cache import QueryEmbeddingCache
from app.settings import BACKEND_DIR, Settings, load_settings

FRONTEND_ORIGIN = "http://127.0.0.1:3000"


def create_app(
    *,
    settings_loader: Callable[[], Settings] = load_settings,
    project_root: Path | None = None,
    index_dir: Path = BACKEND_DIR / "indexes",
    embedder_factory: Callable[[], Embedder] = configured_embedder,
) -> FastAPI:
    proxy_token = os.environ.get("LAABH_PROXY_TOKEN", "").encode("utf-8")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        state = application.state
        settings = state.settings = settings_loader()
        state.data_mode = validate_data_mode(settings.laabh_data_mode)
        state.search_mode = validate_search_mode(settings.laabh_search_mode)
        state.catalogue = state.search_engine = state.index = state.embeddings = None
        state.warning = "catalogue_unavailable"
        try:
            catalogue = Catalogue.load(state.data_mode, project_root)
        except CatalogueLoadError as error:
            logging.getLogger(__name__).error(
                "Unable to load the %s catalogue. %s", state.data_mode.value, error,
            )
        except CatalogueError:
            logging.getLogger(__name__).error(
                "Unable to validate the %s catalogue. Run the runtime contract validator.",
                state.data_mode.value,
            )
        else:
            state.catalogue = catalogue
            state.search_engine = GuidedSearchEngine(catalogue)
            state.warning = "index_unavailable"
            try:
                index = load_index(
                    data_mode=state.data_mode.value, search_mode=state.search_mode,
                    catalogue=catalogue, index_root=index_dir,
                    expected_model=settings.bharatgen_model_id if state.search_mode == "param2" else None,
                )
            except (SearchIndexError, OSError, TypeError, ValueError):
                pass
            else:
                try:
                    if state.search_mode == "param2":
                        state.embeddings = QueryEmbeddingCache(embedder_factory())
                except EmbeddingError:
                    state.warning = "embedding_unavailable"
                else:
                    state.index = index
                    state.warning = None
        yield

    application = FastAPI(title="LAABH", lifespan=lifespan)
    application.state.settings = settings_loader()

    @application.middleware("http")
    async def restrict_browser_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        origin = request.headers.get("origin")
        if request.url.path.startswith("/api/") and origin not in (None, FRONTEND_ORIGIN):
            return JSONResponse(status_code=403, content={"detail": "Origin not allowed."})
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        presented_token = request.headers.get("x-laabh-proxy-token", "").encode("utf-8")
        if proxy_token and not compare_digest(proxy_token, presented_token):
            return JSONResponse(
                status_code=403, content={"detail": "Access denied."},
                headers={"Cache-Control": "no-store"},
            )
        try:
            response = await call_next(request)
        except Exception:
            logging.getLogger(__name__).error("Unhandled API request failure")
            response = JSONResponse(status_code=500, content={"detail": "Service unavailable."})
        response.headers["Cache-Control"] = "no-store"
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[FRONTEND_ORIGIN],
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "Invalid request."})

    application.include_router(router)
    application.include_router(transition_router)

    @application.get("/")
    def home() -> dict[str, str]:
        return {"name": "LAABH"}

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()

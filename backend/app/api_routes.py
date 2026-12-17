import json
import re
import secrets

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.api_models import EvaluationRequest, HealthResponse, ReadinessRequest, SchemeDetail, SearchRequest, SearchResponse
from app.catalogue import Catalogue, CatalogueMode, ChecklistPath
from app.embeddings import EmbeddingError
from app.search import SchemeSearchEngine, SearchError
from app.search_flow import (
    InvalidAnswer, documents_for, evidence_for, readiness_for, run_search, search_state,
    scheme_evaluation,
)

router = APIRouter(prefix="/api")
SESSION_COOKIE = "laabh_search_session"
_SESSION_ID = re.compile(r"[\w-]{32}", re.ASCII)


@router.get("/health")
def api_health(request: Request) -> HealthResponse:
    state = request.app.state
    return HealthResponse(
        status="ok", data_mode=state.data_mode, search_mode=state.search_mode,
        catalogue_fingerprint=state.catalogue.fingerprint if state.catalogue else None,
        catalogue_ready=state.catalogue is not None, search_ready=state.index is not None,
    )


def _parse_answers(request: Request) -> dict[str, str]:
    """Read confirmed answers from either ?answers=<json> or repeated field=value params."""
    params = request.query_params
    if "answers" in params:
        try:
            parsed = json.loads(params["answers"])
        except (ValueError, TypeError):
            raise HTTPException(422, "Invalid request.") from None
        if not isinstance(parsed, dict):
            raise HTTPException(422, "Invalid request.")
        return {str(k): str(v) for k, v in parsed.items()}
    reserved = {"path", "held"}
    return {
        key: value
        for key, value in params.multi_items()
        if key not in reserved and value is not None
    }


@router.get("/schemes/{id}/evaluation")
def scheme_evaluation_endpoint(id: str, request: Request) -> JSONResponse:
    catalogue: Catalogue | None = request.app.state.catalogue
    if catalogue is None:
        raise HTTPException(503, "Catalogue unavailable.")
    scheme = catalogue.get_scheme(id)
    if scheme is None:
        raise HTTPException(404, "Scheme not found.")
    path_raw = request.query_params.get("path", ChecklistPath.FRESH.value)
    try:
        path = ChecklistPath(path_raw)
    except ValueError:
        raise HTTPException(422, "Invalid request.") from None
    held = [value for key, value in request.query_params.multi_items() if key == "held"]
    result = scheme_evaluation(
        catalogue, id, _parse_answers(request),
        path=path, documents_held=held or None,
    )
    return JSONResponse(result.to_dict())


@router.post("/schemes/{id}/evaluation")
def evaluate_scheme(id: str, payload: EvaluationRequest, request: Request) -> JSONResponse:
    catalogue: Catalogue | None = request.app.state.catalogue
    if catalogue is None:
        raise HTTPException(503, "Catalogue unavailable.")
    if catalogue.get_scheme(id) is None:
        raise HTTPException(404, "Scheme not found.")
    return JSONResponse(scheme_evaluation(catalogue, id, payload.answers).to_dict())


@router.post("/schemes/{id}/readiness")
def scheme_readiness(id: str, payload: ReadinessRequest, request: Request) -> JSONResponse:
    catalogue: Catalogue | None = request.app.state.catalogue
    if catalogue is None:
        raise HTTPException(503, "Catalogue unavailable.")
    scheme = catalogue.get_scheme(id)
    if scheme is None:
        raise HTTPException(404, "Scheme not found.")
    result = readiness_for(
        catalogue, id, payload.held_document_ids, payload.answers, path=ChecklistPath(payload.path),
    )
    return JSONResponse(result.to_dict())


@router.get("/schemes/{id}")
def scheme_detail(id: str, request: Request) -> SchemeDetail:
    catalogue: Catalogue | None = request.app.state.catalogue
    if catalogue is None:
        raise HTTPException(503, "Catalogue unavailable.")
    scheme = catalogue.get_scheme(id)
    if scheme is None:
        raise HTTPException(404, "Scheme not found.")
    return SchemeDetail(
        data_mode=catalogue.mode, catalogue_fingerprint=catalogue.fingerprint, scheme=scheme, documents=documents_for(catalogue, id, {}),
        evidence=evidence_for(catalogue, id),
    )


@router.post("/search", responses={422: {"description": "Invalid request"}})
def search(payload: SearchRequest, request: Request, response: Response) -> SearchResponse:
    response.headers["Cache-Control"] = "no-store"
    state = request.app.state
    reply = SearchResponse(
        action="unavailable", data_mode=state.data_mode, search_mode=state.search_mode,
        revision=payload.revision,
    )
    if state.data_mode is CatalogueMode.SAMPLE:
        reply.warnings.append("sample_data")
    catalogue: Catalogue | None = state.catalogue
    reply.catalogue_fingerprint = catalogue.fingerprint if catalogue else None
    if catalogue is not None and payload.catalogue_fingerprint and payload.catalogue_fingerprint != reply.catalogue_fingerprint:
        reply.warnings.append("dataset_changed")
        return reply
    if catalogue is None or state.index is None:
        reply.warnings.append(state.warning)
        return reply

    try:
        snapshot = search_state(catalogue, payload)
    except InvalidAnswer:
        raise HTTPException(422, "Invalid request.") from None

    embedder = None
    if state.embeddings is not None:
        session = payload.session_id or request.cookies.get(SESSION_COOKIE, "")
        if not _SESSION_ID.fullmatch(session):
            session = secrets.token_urlsafe(24)
            response.set_cookie(
                SESSION_COOKIE, session, httponly=True, samesite="strict",
                secure=request.url.scheme == "https", path="/api/search",
                max_age=state.embeddings.ttl,
            )
        embedder = state.embeddings.for_session(session)

    engine = SchemeSearchEngine(catalogue=catalogue, loaded_index=state.index, embedder=embedder)
    try:
        return run_search(catalogue, engine, snapshot, reply, payload.typed_reply)
    except InvalidAnswer:
        raise HTTPException(422, "Invalid request.") from None
    except EmbeddingError as error:
        reply.warnings.append(error.category.value)
        return reply
    except SearchError:
        reply.warnings.append("search_failed")
        return reply

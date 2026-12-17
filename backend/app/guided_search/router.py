"""FastAPI routes for guided multilingual search transitions."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.catalogue import Catalogue
from app.guided_search.engine import GuidedSearchEngine
from app.guided_search.state import (
    SUPPORTED_LOCALES,
    SearchAction,
    SearchState,
    TransitionResult,
)

router = APIRouter(prefix="/api/search", tags=["guided-search"])


class TransitionRequest(BaseModel):
    state: SearchState = Field(default_factory=SearchState)
    action: SearchAction
    request_id: str | None = None


class SearchMetaResponse(BaseModel):
    mode: str
    search_mode: str
    fingerprint: str
    scheme_count: int
    supported_locales: list[str]


def _get_engine(request: Request) -> tuple[Catalogue, GuidedSearchEngine]:
    engine = request.app.state.search_engine
    catalogue = request.app.state.catalogue
    if engine is None or catalogue is None:
        raise HTTPException(503, "Catalogue unavailable. Check the backend startup log.")
    return catalogue, engine


@router.get("/meta", response_model=SearchMetaResponse)
def get_search_meta(request: Request) -> SearchMetaResponse:
    catalogue, _ = _get_engine(request)
    return SearchMetaResponse(
        mode=catalogue.mode.value,
        search_mode=request.app.state.settings.laabh_search_mode,
        fingerprint=catalogue.fingerprint,
        scheme_count=len(catalogue.list_schemes()),
        supported_locales=list(SUPPORTED_LOCALES),
    )


@router.post("/transition", response_model=TransitionResult)
def post_search_transition(
    payload: TransitionRequest,
    request: Request,
) -> TransitionResult:
    if request.app.state.settings.laabh_search_mode != "local":
        raise HTTPException(503, "Use the Param 2 search endpoint.")
    _, engine = _get_engine(request)
    return engine.apply_transition(
        payload.state,
        payload.action,
        request_id=payload.request_id,
    )

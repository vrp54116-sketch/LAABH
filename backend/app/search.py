"""Shared backend search interface for local keyword baseline and Param 2 embeddings."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from app.catalogue import (
    Catalogue,
    EligibilityRule,
    RuleExpression,
    RuleGroup,
    RulePredicate,
    SchemeLevel,
    SchemeRecord,
    WindowStatus,
    load_catalogue,
)
from app.embeddings import Embedder
from app.indexing import (
    IndexCompatibilityError,
    IndexedPassage,
    LoadedIndex,
    PassageField,
    load_index,
    validate_data_mode,
    validate_search_mode,
    validate_vector_matrix,
)
from app.param2 import configured_embedder
from app.settings import Settings, load_settings
from app.text_norm import TEXT_VERSION, expand_local_tokens, local_concepts_for_token, normalize_tokens

type ScoreKind = Literal["local_keyword_cosine", "param2_cosine"]

DEFAULT_LOCAL_MIN_SIMILARITY = 0.11
DEFAULT_PARAM2_MIN_SIMILARITY = 0.25

_FIELD_TIE_PRIORITY: dict[PassageField, int] = {
    "name": 0,
    "problem_description": 1,
    "benefit": 2,
    "need": 3,
    "category": 4,
    "retrieval": 5,
    "alias": 6,
}

_NATIONWIDE_MARKERS: frozenset[str] = frozenset({"all india", "in-all"})
_DOMICILE_RULE_FIELDS: frozenset[str] = frozenset({"state", "domicile", "domicile_state", "permanent_residence"})


class SearchError(Exception):
    """Base exception for LAABH search operations."""


class SearchValidationError(SearchError):
    """Raised when query vectors, dimensions, or search parameters are invalid."""


@dataclass(frozen=True)
class SearchConfig:
    """Configurable similarity thresholds and result limits."""

    local_min_similarity: float = DEFAULT_LOCAL_MIN_SIMILARITY
    param2_min_similarity: float = DEFAULT_PARAM2_MIN_SIMILARITY
    top_k: int = 10

    def __post_init__(self) -> None:
        if self.top_k < 1:
            raise SearchValidationError("top_k must be at least 1.")
        if not math.isfinite(self.local_min_similarity):
            raise SearchValidationError("local_min_similarity must be finite.")
        if not math.isfinite(self.param2_min_similarity):
            raise SearchValidationError("param2_min_similarity must be finite.")

    def threshold_for(self, search_mode: str, override: float | None = None) -> float:
        value = (
            override
            if override is not None
            else (
                self.local_min_similarity
                if search_mode == "local"
                else self.param2_min_similarity
            )
        )
        if not math.isfinite(value):
            raise SearchValidationError("min_similarity threshold must be finite.")
        return float(value)


@dataclass(frozen=True)
class SearchScope:
    """Explicit scope restrictions applied separately from semantic/keyword meaning.

    Note: `place_of_study` is recorded for transparency and is NEVER treated as
    `confirmed_domicile` for domicile-restricted schemes.
    """

    confirmed_domicile: str | None = None
    place_of_study: str | None = None
    level: SchemeLevel | str | None = None
    category: str | None = None
    need: str | None = None
    window_status: WindowStatus | str | None = None
    exclude_closed_windows: bool = False


@dataclass(frozen=True)
class SupportingPassage:
    """Strongest indexed passage supporting a matched scheme."""

    passage_id: str
    scheme_id: str
    language: str
    field: PassageField
    text: str


@dataclass(frozen=True)
class SearchCandidate:
    """Distinct scheme candidate returned by the shared search interface."""

    scheme_id: str
    official_name: str | None
    similarity_score: float
    score_kind: ScoreKind
    supporting_passage: SupportingPassage
    jurisdictions: tuple[str, ...]
    level: SchemeLevel
    window_status: WindowStatus | None
    domicile_requirements: tuple[str, ...]
    domicile_confirmed: bool | None


@dataclass(frozen=True)
class SearchResponse:
    """Structured search response shared by local keyword and Param 2 paths."""

    query: str
    search_mode: str
    search_label: str
    data_mode: str
    data_fingerprint: str
    model: str
    text_version: str
    dimensions: int
    min_similarity: float
    scope_applied: SearchScope
    candidates: tuple[SearchCandidate, ...]
    similarity_is_eligibility_probability: Literal[False] = False


def _iter_predicates(expr: RuleExpression) -> list[RulePredicate]:
    if isinstance(expr, RuleGroup):
        out: list[RulePredicate] = []
        for child in expr.children:
            out.extend(_iter_predicates(child))
        return out
    return [expr]


def _extract_domicile_requirements(
    scheme: SchemeRecord,
    rules: tuple[EligibilityRule, ...],
) -> tuple[str, ...]:
    """Identify explicit state/domicile requirements without inferring from queries."""
    rule_states: list[str] = []
    for rule in rules:
        for pred in _iter_predicates(rule.expression):
            if pred.field in _DOMICILE_RULE_FIELDS:
                if isinstance(pred.value, str) and pred.value.strip():
                    rule_states.append(pred.value.strip())
                elif isinstance(pred.value, tuple):
                    for val in pred.value:
                        if isinstance(val, str) and val.strip():
                            rule_states.append(val.strip())

    jurisdictions = [j.strip() for j in scheme.jurisdictions if j.strip()]
    is_nationwide = any(j.casefold() in _NATIONWIDE_MARKERS for j in jurisdictions)
    if is_nationwide and not rule_states:
        return ()

    combined: list[str] = []
    seen_lower: set[str] = set()
    for val in [*rule_states, *[j for j in jurisdictions if j.casefold() not in _NATIONWIDE_MARKERS]]:
        key = val.casefold()
        if key not in seen_lower:
            seen_lower.add(key)
            combined.append(val)
    return tuple(combined)


def _scheme_matches_scope(
    scheme: SchemeRecord,
    rules: tuple[EligibilityRule, ...],
    scope: SearchScope,
) -> tuple[bool, tuple[str, ...], bool | None]:
    """Evaluate explicit scope restrictions separately from passage meaning."""
    if scope.level is not None:
        target_level = (
            scope.level if isinstance(scope.level, SchemeLevel) else SchemeLevel(scope.level)
        )
        if scheme.level is not target_level:
            return False, (), None

    if scope.category is not None and scope.category.strip():
        target_cat = scope.category.strip().casefold()
        if target_cat not in {c.casefold() for c in scheme.categories}:
            return False, (), None

    if scope.need is not None and scope.need.strip():
        target_need = scope.need.strip().casefold()
        if target_need not in {n.casefold() for n in scheme.needs}:
            return False, (), None

    if scope.window_status is not None:
        target_win = (
            scope.window_status
            if isinstance(scope.window_status, WindowStatus)
            else WindowStatus(scope.window_status)
        )
        if scheme.window is None or scheme.window.status is not target_win:
            return False, (), None

    if scope.exclude_closed_windows:
        if scheme.window is not None and scheme.window.status is WindowStatus.CLOSED:
            return False, (), None

    domicile_reqs = _extract_domicile_requirements(scheme, rules)
    confirmed_domicile = (
        scope.confirmed_domicile.strip()
        if scope.confirmed_domicile is not None and scope.confirmed_domicile.strip()
        else None
    )

    if confirmed_domicile is not None:
        if domicile_reqs:
            allowed_lower = {req.casefold() for req in domicile_reqs}
            if confirmed_domicile.casefold() not in allowed_lower:
                return False, domicile_reqs, False
            return True, domicile_reqs, True
        return True, (), True

    # No confirmed domicile provided: never use place_of_study or query text as domicile.
    domicile_confirmed: bool | None = False if domicile_reqs else None
    return True, domicile_reqs, domicile_confirmed


def _validate_query_vector(raw_vector: object, expected_dim: int) -> NDArray[np.float64]:
    if not isinstance(raw_vector, (list, np.ndarray)):
        raise SearchValidationError("Query vector must be a 1D numeric sequence.")
    try:
        arr = np.asarray(raw_vector, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise SearchValidationError(f"Query vector contains non-numeric components: {exc}") from exc
    if arr.ndim != 1:
        raise SearchValidationError(f"Query vector must be 1D, got {arr.ndim}D.")
    if arr.shape[0] != expected_dim:
        raise SearchValidationError(
            f"Query vector dimension mismatch: expected {expected_dim}, got {arr.shape[0]}."
        )
    if not np.all(np.isfinite(arr)):
        raise SearchValidationError("Query vector contains non-finite values.")
    norm = float(np.linalg.norm(arr))
    if norm <= 0.0:
        raise SearchValidationError("Query vector is a zero vector.")
    return arr


def _cosine_similarities(
    matrix: NDArray[np.float64],
    query_vec: NDArray[np.float64],
) -> NDArray[np.float64]:
    validated_matrix = validate_vector_matrix(
        matrix,
        expected_rows=matrix.shape[0],
        expected_dim=query_vec.shape[0],
        context="search matrix",
    )
    doc_norms = np.linalg.norm(validated_matrix, axis=1)
    q_norm = float(np.linalg.norm(query_vec))
    if q_norm <= 0.0 or not math.isfinite(q_norm):
        raise SearchValidationError("Query vector norm must be finite and positive.")
    raw_scores = (validated_matrix @ query_vec) / (doc_norms * q_norm)
    clipped = np.clip(raw_scores, -1.0, 1.0)
    if not np.all(np.isfinite(clipped)):
        raise SearchValidationError("Computed similarity scores contain non-finite values.")
    return clipped


def _build_local_query_vector(
    query: str, loaded_index: LoadedIndex
) -> tuple[NDArray[np.float64], float] | None:
    if loaded_index.vocab is None or loaded_index.idf is None:
        raise IndexCompatibilityError("Local keyword index is missing vocab or idf metadata.")
    base_tokens = normalize_tokens(query)
    if not base_tokens:
        return None
    tokens = expand_local_tokens(query)
    term_to_idx = {term: idx for idx, term in enumerate(loaded_index.vocab)}
    counts = Counter(tok for tok in tokens if tok in term_to_idx)
    if not counts:
        return None
    q_vec = np.zeros((loaded_index.manifest.dimensions,), dtype=np.float64)
    for term, count in counts.items():
        col = term_to_idx[term]
        q_vec[col] = (1.0 + math.log(count)) * loaded_index.idf[col]
    in_vocab_sq = float(np.dot(q_vec, q_vec))
    if in_vocab_sq <= 0.0 or not math.isfinite(in_vocab_sq):
        return None
    # Penalize out-of-vocabulary query words so queries mixing one known keyword
    # with unknown domain nouns (e.g. "US student visa") are scaled by vocab coverage.
    oov_counts = Counter(
        tok
        for tok in base_tokens
        if tok not in term_to_idx
        and not any(c in term_to_idx for c in local_concepts_for_token(tok))
    )
    oov_idf = float(np.max(loaded_index.idf))
    oov_sq = sum(((1.0 + math.log(cnt)) * oov_idf) ** 2 for cnt in oov_counts.values())
    coverage = in_vocab_sq / (in_vocab_sq + oov_sq)
    return q_vec / math.sqrt(in_vocab_sq), coverage


class SchemeSearchEngine:
    """Shared search interface over a loaded catalogue and compatible search index."""

    def __init__(
        self,
        *,
        catalogue: Catalogue,
        loaded_index: LoadedIndex,
        embedder: Embedder | None = None,
        config: SearchConfig | None = None,
    ) -> None:
        if loaded_index.manifest.data_mode != catalogue.mode.value:
            raise IndexCompatibilityError(
                f"Index data_mode {loaded_index.manifest.data_mode!r} does not match "
                f"catalogue mode {catalogue.mode.value!r}."
            )
        if loaded_index.manifest.data_fingerprint != catalogue.fingerprint:
            raise IndexCompatibilityError(
                "Index data_fingerprint does not match the active catalogue."
            )
        self._catalogue = catalogue
        self._index = loaded_index
        self._embedder = embedder
        self._config = config if config is not None else SearchConfig()

    @property
    def manifest(self):
        return self._index.manifest

    def search(
        self,
        query: str,
        *,
        scope: SearchScope | None = None,
        min_similarity: float | None = None,
        top_k: int | None = None,
    ) -> SearchResponse:
        if not isinstance(query, str):
            raise SearchValidationError("Search query must be a string.")
        active_scope = scope if scope is not None else SearchScope()
        limit = top_k if top_k is not None else self._config.top_k
        if limit < 1:
            raise SearchValidationError("top_k must be at least 1.")

        manifest = self._index.manifest
        threshold = self._config.threshold_for(manifest.search_mode, min_similarity)
        score_kind: ScoreKind = (
            "local_keyword_cosine" if manifest.search_mode == "local" else "param2_cosine"
        )

        cleaned_query = query.strip()
        if not cleaned_query:
            return SearchResponse(
                query=query,
                search_mode=manifest.search_mode,
                search_label=manifest.label,
                data_mode=manifest.data_mode,
                data_fingerprint=manifest.data_fingerprint,
                model=manifest.model,
                text_version=manifest.text_version,
                dimensions=manifest.dimensions,
                min_similarity=threshold,
                scope_applied=active_scope,
                candidates=(),
            )

        if manifest.search_mode == "local":
            built = _build_local_query_vector(cleaned_query, self._index)
            if built is None:
                return SearchResponse(
                    query=query,
                    search_mode=manifest.search_mode,
                    search_label=manifest.label,
                    data_mode=manifest.data_mode,
                    data_fingerprint=manifest.data_fingerprint,
                    model=manifest.model,
                    text_version=manifest.text_version,
                    dimensions=manifest.dimensions,
                    min_similarity=threshold,
                    scope_applied=active_scope,
                    candidates=(),
                )
            q_vec, oov_coverage = built
            scores = _cosine_similarities(self._index.vectors, q_vec) * oov_coverage
        else:
            active_embedder = (
                self._embedder if self._embedder is not None else configured_embedder()
            )
            embedded = active_embedder.embed([cleaned_query], "query")
            if len(embedded) != 1:
                raise SearchValidationError(
                    f"Expected exactly 1 query vector, got {len(embedded)}."
                )
            q_vec = _validate_query_vector(embedded[0], manifest.dimensions)
            scores = _cosine_similarities(self._index.vectors, q_vec)

        # Evaluate explicit scope restrictions separately per scheme.
        allowed_schemes: dict[str, tuple[SchemeRecord, tuple[str, ...], bool | None]] = {}
        for scheme in self._catalogue.list_schemes():
            rules = self._catalogue.resolve_rules(scheme.id)
            matched, domicile_reqs, domicile_confirmed = _scheme_matches_scope(
                scheme, rules, active_scope
            )
            if matched:
                allowed_schemes[scheme.id] = (scheme, domicile_reqs, domicile_confirmed)

        # Collapse repeated passages by scheme_id, keeping the strongest supporting passage.
        best_by_scheme: dict[str, tuple[float, IndexedPassage]] = {}
        for idx, passage in enumerate(self._index.passages):
            if passage.scheme_id not in allowed_schemes:
                continue
            score = float(scores[idx])
            existing = best_by_scheme.get(passage.scheme_id)
            if existing is None:
                best_by_scheme[passage.scheme_id] = (score, passage)
                continue
            prev_score, prev_passage = existing
            cur_key = (
                -score,
                _FIELD_TIE_PRIORITY[passage.field],
                passage.language,
                passage.passage_id,
            )
            prev_key = (
                -prev_score,
                _FIELD_TIE_PRIORITY[prev_passage.field],
                prev_passage.language,
                prev_passage.passage_id,
            )
            if cur_key < prev_key:
                best_by_scheme[passage.scheme_id] = (score, passage)

        candidates: list[SearchCandidate] = []
        for scheme_id, (best_score, passage) in best_by_scheme.items():
            if best_score < threshold or best_score <= 0.0:
                continue
            scheme, domicile_reqs, domicile_confirmed = allowed_schemes[scheme_id]
            candidates.append(
                SearchCandidate(
                    scheme_id=scheme_id,
                    official_name=scheme.name,
                    similarity_score=best_score,
                    score_kind=score_kind,
                    supporting_passage=SupportingPassage(
                        passage_id=passage.passage_id,
                        scheme_id=passage.scheme_id,
                        language=passage.language,
                        field=passage.field,
                        text=passage.text,
                    ),
                    jurisdictions=scheme.jurisdictions,
                    level=scheme.level,
                    window_status=scheme.window.status if scheme.window is not None else None,
                    domicile_requirements=domicile_reqs,
                    domicile_confirmed=domicile_confirmed,
                )
            )

        # Deterministic ranking: primary similarity descending, scheme_id ascending on ties.
        candidates.sort(key=lambda c: (-c.similarity_score, c.scheme_id))

        return SearchResponse(
            query=query,
            search_mode=manifest.search_mode,
            search_label=manifest.label,
            data_mode=manifest.data_mode,
            data_fingerprint=manifest.data_fingerprint,
            model=manifest.model,
            text_version=manifest.text_version,
            dimensions=manifest.dimensions,
            min_similarity=threshold,
            scope_applied=active_scope,
            candidates=tuple(candidates[:limit]),
        )


def search_schemes(
    query: str,
    *,
    settings: Settings | None = None,
    data_mode: str | None = None,
    search_mode: str | None = None,
    model_id: str | None = None,
    scope: SearchScope | None = None,
    config: SearchConfig | None = None,
    min_similarity: float | None = None,
    top_k: int | None = None,
    embedder: Embedder | None = None,
    catalogue: Catalogue | None = None,
    project_root: Path | None = None,
    index_root: Path | None = None,
    text_version: str = TEXT_VERSION,
) -> SearchResponse:
    """Shared search entrypoint for both local keyword baseline and Param 2 mode."""
    active_settings = settings if settings is not None else load_settings()
    resolved_data = validate_data_mode(
        data_mode if data_mode is not None else active_settings.laabh_data_mode
    ).value
    resolved_search = validate_search_mode(
        search_mode if search_mode is not None else active_settings.laabh_search_mode
    )

    active_catalogue = (
        catalogue
        if catalogue is not None
        else load_catalogue(mode=resolved_data, project_root=project_root)
    )
    expected_model = model_id
    if expected_model is None and resolved_search == "param2" and active_settings.bharatgen_model_id:
        expected_model = active_settings.bharatgen_model_id

    loaded_index = load_index(
        data_mode=resolved_data,
        search_mode=resolved_search,
        catalogue=active_catalogue,
        expected_model=expected_model,
        expected_text_version=text_version,
        index_root=index_root,
    )
    engine = SchemeSearchEngine(
        catalogue=active_catalogue,
        loaded_index=loaded_index,
        embedder=embedder,
        config=config,
    )
    return engine.search(
        query,
        scope=scope,
        min_similarity=min_similarity,
        top_k=top_k,
    )

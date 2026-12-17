"""Resumable search index builder and loader for LAABH local and Param 2 modes."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Literal

import numpy as np
from numpy.typing import NDArray

from app.catalogue import (
    Catalogue,
    CatalogueMode,
    SchemeRecord,
    load_catalogue,
)
from app.embeddings import Embedder, EmbeddingError, EmbeddingErrorCategory
from app.param2 import configured_embedder
from app.settings import BACKEND_DIR, Settings, load_settings
from app.text_norm import (
    LOCAL_MODEL_ID,
    LOCAL_SEARCH_LABEL,
    TEXT_VERSION,
    detect_script_language,
    expand_local_tokens,
)

type SearchMode = Literal["local", "param2"]
type PassageField = Literal[
    "name",
    "alias",
    "problem_description",
    "benefit",
    "category",
    "need",
    "retrieval",
]

DEFAULT_INDEXES_DIR: Path = BACKEND_DIR / "indexes"
MANIFEST_SCHEMA_VERSION = 1
PARAM2_SEARCH_LABEL = "param2"

_VALID_DATA_MODES: frozenset[str] = frozenset({"sample", "real"})
_VALID_SEARCH_MODES: frozenset[str] = frozenset({"local", "param2"})

# Defensive scrubbing of accidental raw contact artifacts if ever present in text.
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b")


class IndexError(Exception):
    """Base error for LAABH search index operations."""


class IndexBuildError(IndexError):
    """Raised when building or validating a search index fails."""


class IndexCompatibilityError(IndexError):
    """Raised when a loaded index is incompatible with the active mode, model, or dataset."""


@dataclass(frozen=True)
class IndexedPassage:
    """Single identifiable searchable passage extracted from approved catalogue data."""

    passage_id: str
    scheme_id: str
    language: str
    field: PassageField
    text: str
    text_hash: str


@dataclass(frozen=True)
class IndexManifest:
    """Metadata describing a committed search index snapshot."""

    schema_version: int
    data_mode: str
    search_mode: str
    label: str
    data_fingerprint: str
    model: str
    text_version: str
    dimensions: int
    passage_count: int
    scheme_count: int
    snapshot_id: str
    built_at: str


@dataclass(frozen=True)
class Param2Limits:
    """Documented operational limits for Param 2 embedding requests."""

    max_batch_size: int = 1
    max_chars_per_input: int | None = None
    max_requests_per_minute: int | None = None

    def __post_init__(self) -> None:
        if self.max_batch_size < 1:
            raise IndexBuildError("max_batch_size must be at least 1.")
        if self.max_chars_per_input is not None and self.max_chars_per_input < 1:
            raise IndexBuildError("max_chars_per_input must be at least 1.")
        if self.max_requests_per_minute is not None and self.max_requests_per_minute < 1:
            raise IndexBuildError("max_requests_per_minute must be at least 1.")


@dataclass(frozen=True)
class WorkloadEstimate:
    """Pre-flight workload estimate computed prior to any live embedding calls."""

    data_mode: str
    search_mode: str
    data_fingerprint: str
    model: str
    text_version: str
    total_passages: int
    cached_passages: int
    uncached_passages: int
    unique_uncached_texts: int
    total_chars_to_embed: int
    max_batch_size: int
    planned_batches: int
    estimated_requests: int


@dataclass(frozen=True)
class BuildResult:
    """Outcome of a build_index or dry-run workload estimation."""

    manifest: IndexManifest | None
    estimate: WorkloadEstimate
    index_dir: Path
    snapshot_dir: Path | None


@dataclass(frozen=True)
class LoadedIndex:
    """Validated in-memory representation of a committed search index."""

    manifest: IndexManifest
    passages: tuple[IndexedPassage, ...]
    vectors: NDArray[np.float64]
    vocab: tuple[str, ...] | None = None
    idf: NDArray[np.float64] | None = None


def validate_data_mode(mode: str) -> CatalogueMode:
    if mode not in _VALID_DATA_MODES:
        raise IndexBuildError(
            "Unsupported LAABH_DATA_MODE; expected 'sample' or 'real'."
        )
    return CatalogueMode(mode)


def validate_search_mode(mode: str) -> SearchMode:
    if mode not in _VALID_SEARCH_MODES:
        raise IndexBuildError(
            "Unsupported LAABH_SEARCH_MODE; expected 'local' or 'param2'."
        )
    return mode  # type: ignore[return-value]


def resolve_index_dir(
    data_mode: str,
    search_mode: str,
    index_root: Path | None = None,
) -> Path:
    """Resolve an isolated directory per (data_mode, search_mode) so modes never mix."""
    validated_data = validate_data_mode(data_mode)
    validated_search = validate_search_mode(search_mode)
    root = (index_root if index_root is not None else DEFAULT_INDEXES_DIR).resolve()
    return root / validated_data.value / validated_search


def _sanitize_text(raw: str) -> str:
    cleaned = _EMAIL_RE.sub("", raw)
    cleaned = _PHONE_RE.sub("", cleaned)
    return " ".join(cleaned.split()).strip()


def _passage_text_hash(text: str, text_version: str) -> str:
    payload = f"{text_version}\0{text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _format_benefit_text(scheme: SchemeRecord) -> list[str]:
    formatted: list[str] = []
    for benefit in scheme.benefits:
        parts: list[str] = []
        if benefit.label and benefit.label.strip():
            parts.append(benefit.label.strip())
        if benefit.amount_inr is not None:
            amt = (
                str(int(benefit.amount_inr))
                if benefit.amount_inr.is_integer()
                else f"{benefit.amount_inr:.2f}"
            )
            if benefit.period and benefit.period.strip():
                parts.append(f"INR {amt} per {benefit.period.strip()}")
            else:
                parts.append(f"INR {amt}")
        elif benefit.period and benefit.period.strip():
            parts.append(f"Period: {benefit.period.strip()}")
        if benefit.conditions and benefit.conditions.strip():
            parts.append(benefit.conditions.strip())
        combined = _sanitize_text(". ".join(parts))
        if combined:
            formatted.append(combined)
    return formatted


def extract_approved_passages(
    catalogue: Catalogue,
    *,
    text_version: str = TEXT_VERSION,
) -> tuple[IndexedPassage, ...]:
    """Extract only approved catalogue fields and approved multilingual retrieval entries.

    Excludes test labels, user answers, raw contact details, URLs, and review notes.
    """
    passages: list[IndexedPassage] = []
    schemes = sorted(catalogue.list_schemes(), key=lambda s: s.id)

    for scheme in schemes:
        if scheme.name:
            name_text = _sanitize_text(scheme.name)
            if name_text:
                passages.append(
                    IndexedPassage(
                        passage_id=f"{scheme.id}:name:0",
                        scheme_id=scheme.id,
                        language=detect_script_language(name_text),
                        field="name",
                        text=name_text,
                        text_hash=_passage_text_hash(name_text, text_version),
                    )
                )

        for idx, alias in enumerate(scheme.aliases):
            alias_text = _sanitize_text(alias)
            if alias_text:
                passages.append(
                    IndexedPassage(
                        passage_id=f"{scheme.id}:alias:{idx}",
                        scheme_id=scheme.id,
                        language=detect_script_language(alias_text),
                        field="alias",
                        text=alias_text,
                        text_hash=_passage_text_hash(alias_text, text_version),
                    )
                )

        if scheme.summary:
            desc_text = _sanitize_text(scheme.summary)
            if desc_text:
                passages.append(
                    IndexedPassage(
                        passage_id=f"{scheme.id}:problem_description:0",
                        scheme_id=scheme.id,
                        language=detect_script_language(desc_text),
                        field="problem_description",
                        text=desc_text,
                        text_hash=_passage_text_hash(desc_text, text_version),
                    )
                )

        for idx, benefit_text in enumerate(_format_benefit_text(scheme)):
            passages.append(
                IndexedPassage(
                    passage_id=f"{scheme.id}:benefit:{idx}",
                    scheme_id=scheme.id,
                    language=detect_script_language(benefit_text),
                    field="benefit",
                    text=benefit_text,
                    text_hash=_passage_text_hash(benefit_text, text_version),
                )
            )

        if scheme.categories:
            cat_text = _sanitize_text(", ".join(c.replace("_", " ") for c in scheme.categories if c.strip()))
            if cat_text:
                passages.append(
                    IndexedPassage(
                        passage_id=f"{scheme.id}:category:0",
                        scheme_id=scheme.id,
                        language=detect_script_language(cat_text),
                        field="category",
                        text=cat_text,
                        text_hash=_passage_text_hash(cat_text, text_version),
                    )
                )

        if scheme.needs:
            need_text = _sanitize_text(", ".join(n.replace("_", " ") for n in scheme.needs if n.strip()))
            if need_text:
                passages.append(
                    IndexedPassage(
                        passage_id=f"{scheme.id}:need:0",
                        scheme_id=scheme.id,
                        language=detect_script_language(need_text),
                        field="need",
                        text=need_text,
                        text_hash=_passage_text_hash(need_text, text_version),
                    )
                )

        retrieval_entries = sorted(
            catalogue.list_retrieval_entries(scheme_id=scheme.id),
            key=lambda entry: entry.id,
        )
        for entry in retrieval_entries:
            ret_text = _sanitize_text(entry.text)
            if ret_text:
                passages.append(
                    IndexedPassage(
                        passage_id=f"{scheme.id}:retrieval:{entry.id}",
                        scheme_id=scheme.id,
                        language=entry.language,
                        field="retrieval",
                        text=ret_text,
                        text_hash=_passage_text_hash(ret_text, text_version),
                    )
                )

    if not passages:
        raise IndexBuildError("Catalogue produced 0 approved passages to index.")
    return tuple(passages)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with open(tmp_path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


def _atomic_write_json(path: Path, payload: Any) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    _atomic_write_bytes(path, encoded + b"\n")


def _atomic_write_npy(path: Path, array: NDArray[np.float64]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with open(tmp_path, "wb") as handle:
        np.save(handle, array, allow_pickle=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


def _validate_vector_list(
    vector: object,
    *,
    expected_dim: int | None = None,
    context: str = "vector",
) -> list[float]:
    if not isinstance(vector, list) or not vector:
        raise IndexBuildError(f"{context}: must be a non-empty list.")
    if expected_dim is not None and len(vector) != expected_dim:
        raise IndexBuildError(
            f"{context}: inconsistent dimensions (expected {expected_dim}, got {len(vector)})."
        )
    if any(type(val) not in (int, float) for val in vector):
        raise IndexBuildError(f"{context}: contains non-numeric component.")
    floats = [float(val) for val in vector]
    if not all(math.isfinite(val) for val in floats):
        raise IndexBuildError(f"{context}: contains non-finite component.")
    if not any(val != 0.0 for val in floats):
        raise IndexBuildError(f"{context}: zero vector is prohibited.")
    return floats


def validate_vector_matrix(
    vectors: NDArray[np.float64],
    *,
    expected_rows: int,
    expected_dim: int | None = None,
    context: str = "index vectors",
) -> NDArray[np.float64]:
    """Validate 2D float matrix: exact shape, finite values, non-zero rows."""
    if vectors.ndim != 2:
        raise IndexCompatibilityError(
            f"{context}: expected 2D array, got {vectors.ndim}D."
        )
    rows, cols = vectors.shape
    if rows != expected_rows:
        raise IndexCompatibilityError(
            f"{context}: expected {expected_rows} rows, got {rows}."
        )
    if cols <= 0:
        raise IndexCompatibilityError(f"{context}: dimensions must be > 0, got {cols}.")
    if expected_dim is not None and cols != expected_dim:
        raise IndexCompatibilityError(
            f"{context}: dimension mismatch (expected {expected_dim}, got {cols})."
        )
    if not np.all(np.isfinite(vectors)):
        raise IndexCompatibilityError(f"{context}: contains NaN or infinite values.")
    norms = np.linalg.norm(vectors, axis=1)
    if not np.all(norms > 0.0):
        raise IndexCompatibilityError(f"{context}: contains a zero vector.")
    return vectors


def _load_param2_cache(
    cache_dir: Path,
    *,
    data_mode: str,
    search_mode: str,
    model: str,
    text_version: str,
) -> tuple[dict[str, list[float]], int | None]:
    """Load compatible cached vectors from completed batch checkpoints and compacted cache."""
    cached: dict[str, list[float]] = {}
    expected_dim: int | None = None
    if not cache_dir.exists():
        return cached, expected_dim

    candidate_files: list[Path] = []
    compacted = cache_dir / "compacted.json"
    if compacted.is_file():
        candidate_files.append(compacted)
    candidate_files.extend(sorted(cache_dir.glob("batch_*.json")))

    for path in candidate_files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        if (
            payload.get("data_mode") != data_mode
            or payload.get("search_mode") != search_mode
            or payload.get("model") != model
            or payload.get("text_version") != text_version
        ):
            continue
        entries = payload.get("entries")
        if not isinstance(entries, dict):
            continue
        for text_hash, raw_vec in entries.items():
            if not isinstance(text_hash, str):
                continue
            try:
                vec = _validate_vector_list(
                    raw_vec,
                    expected_dim=expected_dim,
                    context=f"cache {path.name}[{text_hash[:8]}]",
                )
            except IndexBuildError:
                continue
            if expected_dim is None:
                expected_dim = len(vec)
            cached[text_hash] = vec

    return cached, expected_dim


def _save_param2_batch_checkpoint(
    cache_dir: Path,
    *,
    build_id: str,
    batch_index: int,
    data_mode: str,
    search_mode: str,
    model: str,
    text_version: str,
    dimensions: int,
    entries: dict[str, list[float]],
) -> Path:
    checkpoint_path = cache_dir / f"batch_{build_id}_{batch_index:05d}.json"
    _atomic_write_json(
        checkpoint_path,
        {
            "schema_version": 1,
            "data_mode": data_mode,
            "search_mode": search_mode,
            "model": model,
            "text_version": text_version,
            "dimensions": dimensions,
            "entries": entries,
        },
    )
    return checkpoint_path


def _compact_param2_cache(
    cache_dir: Path,
    *,
    data_mode: str,
    search_mode: str,
    model: str,
    text_version: str,
    dimensions: int,
    entries: dict[str, list[float]],
) -> None:
    compacted_path = cache_dir / "compacted.json"
    _atomic_write_json(
        compacted_path,
        {
            "schema_version": 1,
            "data_mode": data_mode,
            "search_mode": search_mode,
            "model": model,
            "text_version": text_version,
            "dimensions": dimensions,
            "entries": entries,
        },
    )
    for batch_file in cache_dir.glob("batch_*.json"):
        try:
            batch_file.unlink()
        except OSError:
            pass


def _load_local_token_cache(
    cache_dir: Path,
    *,
    data_mode: str,
    text_version: str,
) -> dict[str, list[str]]:
    path = cache_dir / "local_tokens.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    if (
        payload.get("data_mode") != data_mode
        or payload.get("search_mode") != "local"
        or payload.get("text_version") != text_version
        or payload.get("tokenizer_version") != 3
    ):
        return {}
    raw_entries = payload.get("entries")
    if not isinstance(raw_entries, dict):
        return {}
    valid: dict[str, list[str]] = {}
    for text_hash, tokens in raw_entries.items():
        if isinstance(text_hash, str) and isinstance(tokens, list) and all(
            isinstance(t, str) and t for t in tokens
        ):
            valid[text_hash] = tokens
    return valid


def _save_local_token_cache(
    cache_dir: Path,
    *,
    data_mode: str,
    text_version: str,
    entries: dict[str, list[str]],
) -> None:
    _atomic_write_json(
        cache_dir / "local_tokens.json",
        {
            "schema_version": 1,
            "tokenizer_version": 3,
            "data_mode": data_mode,
            "search_mode": "local",
            "text_version": text_version,
            "entries": entries,
        },
    )


def _tokenize_passage(text: str) -> list[str]:
    tokens = expand_local_tokens(text)
    if tokens:
        return tokens
    # Fallback for edge-case text consisting solely of stopwords: keep raw word tokens.
    fallback = [part for part in text.casefold().split() if part]
    if not fallback:
        raise IndexBuildError("Cannot tokenize an empty passage.")
    return fallback


def _resolve_param2_model(settings: Settings, model_id: str | None) -> str:
    resolved = model_id.strip() if model_id is not None else settings.bharatgen_model_id
    if not resolved:
        raise EmbeddingError(EmbeddingErrorCategory.MISSING_CONFIGURATION)
    return resolved


def _resolve_limits(
    embedder: Embedder | None,
    limits: Param2Limits | None,
) -> Param2Limits:
    if limits is not None:
        return limits
    if embedder is not None:
        attr = getattr(embedder, "limits", None)
        if isinstance(attr, Param2Limits):
            return attr
        protocol = getattr(embedder, "_protocol", None)
        proto_attr = getattr(protocol, "limits", None)
        if isinstance(proto_attr, Param2Limits):
            return proto_attr
    return Param2Limits()


def estimate_index_workload(
    *,
    settings: Settings | None = None,
    data_mode: str | None = None,
    search_mode: str | None = None,
    model_id: str | None = None,
    limits: Param2Limits | None = None,
    project_root: Path | None = None,
    index_root: Path | None = None,
    text_version: str = TEXT_VERSION,
) -> tuple[Catalogue, tuple[IndexedPassage, ...], WorkloadEstimate]:
    """Load the approved catalogue and estimate indexing workload before any live calls."""
    active_settings = settings if settings is not None else load_settings()
    resolved_data = validate_data_mode(
        data_mode if data_mode is not None else active_settings.laabh_data_mode
    ).value
    resolved_search = validate_search_mode(
        search_mode if search_mode is not None else active_settings.laabh_search_mode
    )

    catalogue = load_catalogue(mode=resolved_data, project_root=project_root)
    passages = extract_approved_passages(catalogue, text_version=text_version)
    index_dir = resolve_index_dir(resolved_data, resolved_search, index_root=index_root)
    cache_dir = index_dir / "cache"

    if resolved_search == "local":
        model = LOCAL_MODEL_ID
        token_cache = _load_local_token_cache(
            cache_dir, data_mode=resolved_data, text_version=text_version
        )
        cached_count = sum(1 for p in passages if p.text_hash in token_cache)
        uncached_passages = [p for p in passages if p.text_hash not in token_cache]
        unique_uncached_hashes = {p.text_hash: p.text for p in uncached_passages}
        estimate = WorkloadEstimate(
            data_mode=resolved_data,
            search_mode=resolved_search,
            data_fingerprint=catalogue.fingerprint,
            model=model,
            text_version=text_version,
            total_passages=len(passages),
            cached_passages=cached_count,
            uncached_passages=len(uncached_passages),
            unique_uncached_texts=len(unique_uncached_hashes),
            total_chars_to_embed=sum(len(t) for t in unique_uncached_hashes.values()),
            max_batch_size=len(passages),
            planned_batches=0,
            estimated_requests=0,
        )
        return catalogue, passages, estimate

    resolved_limits = limits if limits is not None else Param2Limits()
    model = (
        model_id.strip()
        if model_id is not None and model_id.strip()
        else (active_settings.bharatgen_model_id or "<unconfigured>")
    )
    vec_cache, _ = _load_param2_cache(
        cache_dir,
        data_mode=resolved_data,
        search_mode=resolved_search,
        model=model,
        text_version=text_version,
    )
    cached_count = sum(1 for p in passages if p.text_hash in vec_cache)
    uncached_passages = [p for p in passages if p.text_hash not in vec_cache]
    unique_uncached: dict[str, IndexedPassage] = {}
    for passage in uncached_passages:
        unique_uncached.setdefault(passage.text_hash, passage)
    unique_count = len(unique_uncached)
    planned_batches = (
        math.ceil(unique_count / resolved_limits.max_batch_size)
        if unique_count > 0
        else 0
    )
    estimate = WorkloadEstimate(
        data_mode=resolved_data,
        search_mode=resolved_search,
        data_fingerprint=catalogue.fingerprint,
        model=model,
        text_version=text_version,
        total_passages=len(passages),
        cached_passages=cached_count,
        uncached_passages=len(uncached_passages),
        unique_uncached_texts=unique_count,
        total_chars_to_embed=sum(len(p.text) for p in unique_uncached.values()),
        max_batch_size=resolved_limits.max_batch_size,
        planned_batches=planned_batches,
        estimated_requests=planned_batches,
    )
    return catalogue, passages, estimate


def _commit_snapshot_and_cleanup(
    *,
    index_dir: Path,
    snapshot_dir: Path,
    manifest: IndexManifest,
) -> None:
    manifest_path = index_dir / "manifest.json"
    _atomic_write_json(
        manifest_path,
        {
            "schema_version": manifest.schema_version,
            "data_mode": manifest.data_mode,
            "search_mode": manifest.search_mode,
            "label": manifest.label,
            "data_fingerprint": manifest.data_fingerprint,
            "model": manifest.model,
            "text_version": manifest.text_version,
            "dimensions": manifest.dimensions,
            "passage_count": manifest.passage_count,
            "scheme_count": manifest.scheme_count,
            "snapshot_id": manifest.snapshot_id,
            "built_at": manifest.built_at,
        },
    )

    snapshots_root = index_dir / "snapshots"
    if snapshots_root.is_dir():
        for entry in snapshots_root.iterdir():
            if entry.is_dir() and entry != snapshot_dir:
                shutil.rmtree(entry, ignore_errors=True)


def _write_passages_json(snapshot_dir: Path, passages: tuple[IndexedPassage, ...]) -> None:
    serialized = [
        {
            "passage_id": p.passage_id,
            "scheme_id": p.scheme_id,
            "language": p.language,
            "field": p.field,
            "text": p.text,
            "text_hash": p.text_hash,
        }
        for p in passages
    ]
    _atomic_write_json(snapshot_dir / "passages.json", serialized)


def build_index(
    *,
    settings: Settings | None = None,
    data_mode: str | None = None,
    search_mode: str | None = None,
    model_id: str | None = None,
    embedder: Embedder | None = None,
    embedder_factory: Callable[[], Embedder] = configured_embedder,
    limits: Param2Limits | None = None,
    project_root: Path | None = None,
    index_root: Path | None = None,
    text_version: str = TEXT_VERSION,
    estimate_only: bool = False,
    on_estimate: Callable[[WorkloadEstimate], None] | None = None,
    before_commit: Callable[[Path], None] | None = None,
) -> BuildResult:
    """Build or resume a search index for the configured data and search modes.

    Preserves any existing committed valid index if an interruption or failure occurs.
    """
    active_settings = settings if settings is not None else load_settings()
    resolved_data = validate_data_mode(
        data_mode if data_mode is not None else active_settings.laabh_data_mode
    ).value
    resolved_search = validate_search_mode(
        search_mode if search_mode is not None else active_settings.laabh_search_mode
    )

    resolved_limits = _resolve_limits(embedder, limits)
    catalogue, passages, estimate = estimate_index_workload(
        settings=active_settings,
        data_mode=resolved_data,
        search_mode=resolved_search,
        model_id=model_id,
        limits=resolved_limits,
        project_root=project_root,
        index_root=index_root,
        text_version=text_version,
    )
    index_dir = resolve_index_dir(resolved_data, resolved_search, index_root=index_root)

    if on_estimate is not None:
        on_estimate(estimate)

    if estimate_only:
        return BuildResult(
            manifest=None,
            estimate=estimate,
            index_dir=index_dir,
            snapshot_dir=None,
        )

    cache_dir = index_dir / "cache"
    snapshot_id = f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    snapshot_dir = index_dir / "snapshots" / snapshot_id
    scheme_count = len({p.scheme_id for p in passages})

    if resolved_search == "local":
        try:
            token_cache = _load_local_token_cache(
                cache_dir, data_mode=resolved_data, text_version=text_version
            )
            updated_tokens: dict[str, list[str]] = {}
            passage_tokens: list[list[str]] = []
            for p in passages:
                if p.text_hash in token_cache:
                    toks = token_cache[p.text_hash]
                elif p.text_hash in updated_tokens:
                    toks = updated_tokens[p.text_hash]
                else:
                    toks = _tokenize_passage(p.text)
                updated_tokens[p.text_hash] = toks
                passage_tokens.append(toks)

            df_counts: Counter[str] = Counter()
            for toks in passage_tokens:
                for term in set(toks):
                    df_counts[term] += 1

            vocab = sorted(df_counts.keys())
            if not vocab:
                raise IndexBuildError("Local keyword index produced an empty vocabulary.")
            term_to_idx = {term: idx for idx, term in enumerate(vocab)}
            num_passages = len(passages)
            num_terms = len(vocab)

            idf = np.array(
                [math.log((1.0 + num_passages) / (1.0 + df_counts[term])) + 1.0 for term in vocab],
                dtype=np.float64,
            )
            matrix = np.zeros((num_passages, num_terms), dtype=np.float64)
            for row_idx, toks in enumerate(passage_tokens):
                tf = Counter(toks)
                for term, count in tf.items():
                    col_idx = term_to_idx[term]
                    matrix[row_idx, col_idx] = (1.0 + math.log(count)) * idf[col_idx]
                norm = float(np.linalg.norm(matrix[row_idx]))
                if norm <= 0.0 or not math.isfinite(norm):
                    raise IndexBuildError(
                        f"Passage {passages[row_idx].passage_id!r} produced invalid local vector."
                    )
                matrix[row_idx] /= norm

            validate_vector_matrix(
                matrix,
                expected_rows=num_passages,
                expected_dim=num_terms,
                context="local keyword build",
            )

            _write_passages_json(snapshot_dir, passages)
            _atomic_write_json(snapshot_dir / "vocab.json", vocab)
            _atomic_write_npy(snapshot_dir / "idf.npy", idf)
            _atomic_write_npy(snapshot_dir / "vectors.npy", matrix)

            if before_commit is not None:
                before_commit(snapshot_dir)

            manifest = IndexManifest(
                schema_version=MANIFEST_SCHEMA_VERSION,
                data_mode=resolved_data,
                search_mode="local",
                label=LOCAL_SEARCH_LABEL,
                data_fingerprint=catalogue.fingerprint,
                model=LOCAL_MODEL_ID,
                text_version=text_version,
                dimensions=num_terms,
                passage_count=num_passages,
                scheme_count=scheme_count,
                snapshot_id=snapshot_id,
                built_at=datetime.now(UTC).isoformat(),
            )
            _save_local_token_cache(
                cache_dir,
                data_mode=resolved_data,
                text_version=text_version,
                entries=updated_tokens,
            )
            _commit_snapshot_and_cleanup(
                index_dir=index_dir,
                snapshot_dir=snapshot_dir,
                manifest=manifest,
            )
            return BuildResult(
                manifest=manifest,
                estimate=estimate,
                index_dir=index_dir,
                snapshot_dir=snapshot_dir,
            )
        except Exception:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
            raise

    # --- Param 2 mode ---
    resolved_model = _resolve_param2_model(active_settings, model_id)
    try:
        vec_cache, cached_dim = _load_param2_cache(
            cache_dir,
            data_mode=resolved_data,
            search_mode="param2",
            model=resolved_model,
            text_version=text_version,
        )

        # Deduplicate uncached texts in deterministic order.
        uncached_unique: list[IndexedPassage] = []
        seen_uncached_hashes: set[str] = set()
        for passage in passages:
            if passage.text_hash not in vec_cache and passage.text_hash not in seen_uncached_hashes:
                seen_uncached_hashes.add(passage.text_hash)
                uncached_unique.append(passage)

        if uncached_unique:
            if resolved_limits.max_chars_per_input is not None:
                for passage in uncached_unique:
                    if len(passage.text) > resolved_limits.max_chars_per_input:
                        raise IndexBuildError(
                            f"Passage {passage.passage_id!r} exceeds documented "
                            f"max_chars_per_input ({len(passage.text)} > {resolved_limits.max_chars_per_input})."
                        )

            active_embedder = embedder if embedder is not None else embedder_factory()
            resolved_limits = _resolve_limits(active_embedder, limits)
            build_id = uuid.uuid4().hex[:12]
            expected_dim = cached_dim
            min_interval = (
                60.0 / resolved_limits.max_requests_per_minute
                if resolved_limits.max_requests_per_minute is not None
                else 0.0
            )
            last_call_at: float | None = None

            for batch_idx, start in enumerate(
                range(0, len(uncached_unique), resolved_limits.max_batch_size)
            ):
                batch = uncached_unique[start : start + resolved_limits.max_batch_size]
                if min_interval > 0.0 and last_call_at is not None:
                    elapsed = time.monotonic() - last_call_at
                    if elapsed < min_interval:
                        time.sleep(min_interval - elapsed)

                last_call_at = time.monotonic()
                vectors = active_embedder.embed([p.text for p in batch], "document")
                if len(vectors) != len(batch):
                    raise IndexBuildError(
                        f"Param 2 returned {len(vectors)} vectors for batch of {len(batch)} passages."
                    )

                batch_entries: dict[str, list[float]] = {}
                for item, raw_vec in zip(batch, vectors):
                    validated = _validate_vector_list(
                        raw_vec,
                        expected_dim=expected_dim,
                        context=f"passage {item.passage_id!r}",
                    )
                    if expected_dim is None:
                        expected_dim = len(validated)
                    batch_entries[item.text_hash] = validated
                    vec_cache[item.text_hash] = validated

                assert expected_dim is not None
                _save_param2_batch_checkpoint(
                    cache_dir,
                    build_id=build_id,
                    batch_index=batch_idx,
                    data_mode=resolved_data,
                    search_mode="param2",
                    model=resolved_model,
                    text_version=text_version,
                    dimensions=expected_dim,
                    entries=batch_entries,
                )

        if not passages:
            raise IndexBuildError("No passages available to build Param 2 index.")

        ordered_rows: list[list[float]] = []
        final_dim: int | None = cached_dim
        for passage in passages:
            vec = vec_cache.get(passage.text_hash)
            if vec is None:
                raise IndexBuildError(
                    f"Missing vector for passage {passage.passage_id!r} after build."
                )
            validated = _validate_vector_list(
                vec,
                expected_dim=final_dim,
                context=f"final matrix passage {passage.passage_id!r}",
            )
            if final_dim is None:
                final_dim = len(validated)
            ordered_rows.append(validated)

        assert final_dim is not None
        matrix = np.array(ordered_rows, dtype=np.float64)
        validate_vector_matrix(
            matrix,
            expected_rows=len(passages),
            expected_dim=final_dim,
            context="param2 build",
        )

        _write_passages_json(snapshot_dir, passages)
        _atomic_write_npy(snapshot_dir / "vectors.npy", matrix)

        if before_commit is not None:
            before_commit(snapshot_dir)

        manifest = IndexManifest(
            schema_version=MANIFEST_SCHEMA_VERSION,
            data_mode=resolved_data,
            search_mode="param2",
            label=PARAM2_SEARCH_LABEL,
            data_fingerprint=catalogue.fingerprint,
            model=resolved_model,
            text_version=text_version,
            dimensions=final_dim,
            passage_count=len(passages),
            scheme_count=scheme_count,
            snapshot_id=snapshot_id,
            built_at=datetime.now(UTC).isoformat(),
        )
        # Retain cache only for active passages (plus previously cached valid entries for reuse).
        _compact_param2_cache(
            cache_dir,
            data_mode=resolved_data,
            search_mode="param2",
            model=resolved_model,
            text_version=text_version,
            dimensions=final_dim,
            entries=vec_cache,
        )
        _commit_snapshot_and_cleanup(
            index_dir=index_dir,
            snapshot_dir=snapshot_dir,
            manifest=manifest,
        )
        return BuildResult(
            manifest=manifest,
            estimate=estimate,
            index_dir=index_dir,
            snapshot_dir=snapshot_dir,
        )
    except Exception:
        shutil.rmtree(snapshot_dir, ignore_errors=True)
        raise


def load_index(
    *,
    data_mode: str,
    search_mode: str,
    catalogue: Catalogue | None = None,
    expected_model: str | None = None,
    expected_text_version: str = TEXT_VERSION,
    index_root: Path | None = None,
) -> LoadedIndex:
    """Load and strictly validate a committed search index without mixing modes or datasets."""
    resolved_data = validate_data_mode(data_mode).value
    resolved_search = validate_search_mode(search_mode)
    index_dir = resolve_index_dir(resolved_data, resolved_search, index_root=index_root)
    manifest_path = index_dir / "manifest.json"
    if not manifest_path.is_file():
        raise IndexCompatibilityError(
            f"Search index manifest not found at {manifest_path}. Run python -m app.build_index first."
        )

    try:
        raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IndexCompatibilityError(f"Corrupt index manifest at {manifest_path}: {exc}") from exc

    if not isinstance(raw_manifest, dict):
        raise IndexCompatibilityError("Index manifest must be a JSON object.")

    required_keys = (
        "schema_version",
        "data_mode",
        "search_mode",
        "label",
        "data_fingerprint",
        "model",
        "text_version",
        "dimensions",
        "passage_count",
        "scheme_count",
        "snapshot_id",
        "built_at",
    )
    for key in required_keys:
        if key not in raw_manifest:
            raise IndexCompatibilityError(f"Index manifest missing required field {key!r}.")

    manifest = IndexManifest(
        schema_version=int(raw_manifest["schema_version"]),
        data_mode=str(raw_manifest["data_mode"]),
        search_mode=str(raw_manifest["search_mode"]),
        label=str(raw_manifest["label"]),
        data_fingerprint=str(raw_manifest["data_fingerprint"]),
        model=str(raw_manifest["model"]),
        text_version=str(raw_manifest["text_version"]),
        dimensions=int(raw_manifest["dimensions"]),
        passage_count=int(raw_manifest["passage_count"]),
        scheme_count=int(raw_manifest["scheme_count"]),
        snapshot_id=str(raw_manifest["snapshot_id"]),
        built_at=str(raw_manifest["built_at"]),
    )

    if manifest.schema_version != MANIFEST_SCHEMA_VERSION:
        raise IndexCompatibilityError(
            f"Unsupported index schema_version {manifest.schema_version}."
        )
    if manifest.data_mode != resolved_data:
        raise IndexCompatibilityError(
            f"Index data_mode {manifest.data_mode!r} does not match {resolved_data!r}."
        )
    if manifest.search_mode != resolved_search:
        raise IndexCompatibilityError(
            f"Index search_mode {manifest.search_mode!r} does not match {resolved_search!r}."
        )
    if manifest.text_version != expected_text_version:
        raise IndexCompatibilityError(
            f"Index text_version {manifest.text_version!r} does not match {expected_text_version!r}."
        )
    if expected_model is not None and manifest.model != expected_model:
        raise IndexCompatibilityError(
            f"Index model {manifest.model!r} does not match {expected_model!r}."
        )
    if catalogue is not None and manifest.data_fingerprint != catalogue.fingerprint:
        raise IndexCompatibilityError(
            "Index data_fingerprint does not match the active catalogue; rebuild the index."
        )
    if manifest.dimensions <= 0 or manifest.passage_count <= 0:
        raise IndexCompatibilityError("Index manifest dimensions and passage_count must be > 0.")

    snapshot_dir = (index_dir / "snapshots" / manifest.snapshot_id).resolve()
    if not snapshot_dir.is_relative_to(index_dir.resolve()) or not snapshot_dir.is_dir():
        raise IndexCompatibilityError(
            f"Index snapshot directory missing or unsafe: {snapshot_dir}."
        )

    passages_path = snapshot_dir / "passages.json"
    vectors_path = snapshot_dir / "vectors.npy"
    if not passages_path.is_file() or not vectors_path.is_file():
        raise IndexCompatibilityError("Index snapshot is missing passages.json or vectors.npy.")

    raw_passages = json.loads(passages_path.read_text(encoding="utf-8"))
    if not isinstance(raw_passages, list) or len(raw_passages) != manifest.passage_count:
        raise IndexCompatibilityError("Index passages count does not match manifest.passage_count.")

    passages = tuple(
        IndexedPassage(
            passage_id=str(item["passage_id"]),
            scheme_id=str(item["scheme_id"]),
            language=str(item["language"]),
            field=item["field"],
            text=str(item["text"]),
            text_hash=str(item["text_hash"]),
        )
        for item in raw_passages
    )

    try:
        vectors = np.load(vectors_path, allow_pickle=False).astype(np.float64, copy=False)
    except Exception as exc:
        raise IndexCompatibilityError(f"Failed to load index vectors: {exc}") from exc

    validate_vector_matrix(
        vectors,
        expected_rows=manifest.passage_count,
        expected_dim=manifest.dimensions,
        context=f"{resolved_search} index vectors",
    )

    vocab_tuple: tuple[str, ...] | None = None
    idf_arr: NDArray[np.float64] | None = None
    if resolved_search == "local":
        vocab_path = snapshot_dir / "vocab.json"
        idf_path = snapshot_dir / "idf.npy"
        if not vocab_path.is_file() or not idf_path.is_file():
            raise IndexCompatibilityError("Local index snapshot missing vocab.json or idf.npy.")
        vocab_list = json.loads(vocab_path.read_text(encoding="utf-8"))
        if not isinstance(vocab_list, list) or len(vocab_list) != manifest.dimensions:
            raise IndexCompatibilityError("Local index vocab size does not match dimensions.")
        vocab_tuple = tuple(str(term) for term in vocab_list)
        idf_arr = np.load(idf_path, allow_pickle=False).astype(np.float64, copy=False)
        if idf_arr.shape != (manifest.dimensions,) or not np.all(np.isfinite(idf_arr)):
            raise IndexCompatibilityError("Local index idf vector is invalid.")

    return LoadedIndex(
        manifest=manifest,
        passages=passages,
        vectors=vectors,
        vocab=vocab_tuple,
        idf=idf_arr,
    )

"""Runtime file adapters for the LAABH v1 catalogue.

All knowledge of runtime directory paths, approved filenames, CSV headers,
and external JSON/JSONL/CSV field names lives exclusively in this module.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, datetime
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any
from urllib.parse import urlparse

from app.catalogue.errors import (
    CatalogueLoadError,
    CatalogueValidationError,
    UnsafePathError,
)
from app.catalogue.models import (
    ApplicationWindow,
    Benefit,
    CatalogueMetadata,
    CatalogueMode,
    ChecklistDocument,
    ChecklistPath,
    ComparisonOp,
    EligibilityRule,
    EvidenceItem,
    LogicalOp,
    NormalizedCatalogueData,
    PredicateValue,
    Question,
    QuestionOption,
    RetrievalEntry,
    ReviewStatus,
    RuleExpression,
    RuleGroup,
    RulePredicate,
    ScalarValue,
    SchemeLevel,
    SchemeRecord,
    SourceEntry,
    WindowStatus,
)

# Relative runtime directories per mode (never mixed, never falling back).
_MODE_RUNTIME_DIRS: dict[CatalogueMode, tuple[str, ...]] = {
    CatalogueMode.SAMPLE: ("fixtures", "runtime"),
    CatalogueMode.REAL: ("laabh-data", "runtime"),
}
_GENERATED_REAL_RUNTIME_DIR: tuple[str, ...] = ("generated", "real-runtime")

# Approved LAABH v1 runtime files per CONTRACT.md in canonical sorted order.
_SCHEMES_JSON = "schemes.json"
_RULES_JSON = "eligibility/rules.json"
_CHECKLISTS_JSON = "documents/checklists.json"
_QUESTIONS_JSON = "questions/question-bank.json"
_SOURCES_CSV = "sources/registry.csv"
_EVIDENCE_JSONL = "sources/evidence.jsonl"
_RETRIEVAL_JSONL = "multilingual/retrieval.jsonl"

APPROVED_RUNTIME_FILES: tuple[str, ...] = tuple(
    sorted(
        [
            _SCHEMES_JSON,
            _RULES_JSON,
            _CHECKLISTS_JSON,
            _QUESTIONS_JSON,
            _SOURCES_CSV,
            _EVIDENCE_JSONL,
            _RETRIEVAL_JSONL,
        ]
    )
)

_REQUIRED_SOURCES_CSV_HEADER: tuple[str, ...] = (
    "source_id",
    "final_url",
)

_REQUIRED_LANGUAGE_KEYS: tuple[str, ...] = ("en", "hi", "hi-Latn")
_HTTP_URL_PATTERN = re.compile(r"^https?://[^/?#\s]+")
_FIXTURE_ID_PREFIX = "TEST-"


def default_project_root() -> Path:
    """Resolve the repository root relative to this module."""
    return Path(__file__).resolve().parents[3]


def _normalize_mode(mode: CatalogueMode | str) -> CatalogueMode:
    if isinstance(mode, CatalogueMode):
        return mode
    if isinstance(mode, str):
        try:
            return CatalogueMode(mode)
        except ValueError as exc:
            raise CatalogueValidationError(
                f"Unsupported catalogue mode {mode!r}; expected 'sample' or 'real'."
            ) from exc
    raise CatalogueValidationError(f"Invalid catalogue mode type: {type(mode).__name__}")


def _safe_resolve_under(base_dir: Path, relative_parts: tuple[str, ...] | str) -> Path:
    """Resolve a relative path strictly inside base_dir, rejecting traversal or escapes."""
    if isinstance(relative_parts, str):
        raw = relative_parts
        if "\x00" in raw:
            raise UnsafePathError(f"Null byte in path {raw!r}.")
        posix = PurePosixPath(raw)
        if posix.is_absolute() or ".." in posix.parts:
            raise UnsafePathError(f"Unsafe relative path {raw!r}.")
        parts = posix.parts
    else:
        parts = relative_parts
        for part in parts:
            if "\x00" in part or part in ("", ".", "..") or "/" in part or "\\" in part:
                raise UnsafePathError(f"Unsafe path segment {part!r}.")

    resolved_base = base_dir.resolve()
    candidate = resolved_base.joinpath(*parts)
    resolved_candidate = candidate.resolve()
    if not resolved_candidate.is_relative_to(resolved_base):
        raise UnsafePathError(
            f"Path {candidate} resolves outside approved boundary {resolved_base}."
        )
    return resolved_candidate


def _read_approved_bytes(runtime_dir: Path, rel_path: str) -> tuple[bytes, str]:
    """Read raw file bytes strictly read-only and return (bytes, sha256_hex)."""
    file_path = _safe_resolve_under(runtime_dir, rel_path)
    if not file_path.exists():
        raise CatalogueLoadError(
            f"Missing required runtime file '{rel_path}' at {file_path}."
        )
    if not file_path.is_file():
        raise CatalogueLoadError(
            f"Expected regular file for '{rel_path}' at {file_path}."
        )
    raw_bytes = file_path.read_bytes()
    if len(raw_bytes) == 0:
        raise CatalogueValidationError(
            f"Required runtime file '{rel_path}' is empty (0 bytes)."
        )
    return raw_bytes, hashlib.sha256(raw_bytes).hexdigest()


def _decode_utf8(raw_bytes: bytes, rel_path: str) -> str:
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CatalogueValidationError(
            f"Runtime file '{rel_path}' is not valid UTF-8: {exc}"
        ) from exc
    if not text.strip():
        raise CatalogueValidationError(
            f"Runtime file '{rel_path}' contains only whitespace."
        )
    return text


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"{value} is not a valid JSON number")


def _parse_json_array(raw_bytes: bytes, rel_path: str) -> list[dict[str, Any]]:
    text = _decode_utf8(raw_bytes, rel_path)
    try:
        payload = json.loads(text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CatalogueValidationError(
            f"Corrupt JSON in '{rel_path}': {exc}"
        ) from exc
    if not isinstance(payload, list):
        raise CatalogueValidationError(
            f"Expected top-level JSON array in '{rel_path}', got {type(payload).__name__}."
        )
    if not payload:
        raise CatalogueValidationError(
            f"Runtime JSON array '{rel_path}' is empty (0 records)."
        )
    for idx, item in enumerate(payload):
        if not isinstance(item, dict):
            raise CatalogueValidationError(
                f"Expected JSON object at '{rel_path}'[{idx}], got {type(item).__name__}."
            )
    return payload


def _parse_jsonl(raw_bytes: bytes, rel_path: str) -> list[dict[str, Any]]:
    text = _decode_utf8(raw_bytes, rel_path)
    records: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise CatalogueValidationError(
                f"Blank JSONL line in '{rel_path}' at line {line_no}."
            )
        try:
            row = json.loads(line, parse_constant=_reject_json_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            raise CatalogueValidationError(
                f"Corrupt JSONL in '{rel_path}' at line {line_no}: {exc}"
            ) from exc
        if not isinstance(row, dict):
            raise CatalogueValidationError(
                f"Expected JSON object in '{rel_path}' at line {line_no}, got {type(row).__name__}."
            )
        records.append(row)
    if not records:
        raise CatalogueValidationError(
            f"Runtime JSONL file '{rel_path}' is empty (0 records)."
        )
    return records


def _parse_csv_with_header(
    raw_bytes: bytes, rel_path: str, required_columns: tuple[str, ...]
) -> list[dict[str, str]]:
    text = _decode_utf8(raw_bytes, rel_path)
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = next(reader, None)
    except csv.Error as exc:
        raise CatalogueValidationError(f"Malformed CSV header in '{rel_path}': {exc}") from exc

    if header is None:
        raise CatalogueValidationError(f"CSV file '{rel_path}' has no header row.")

    cleaned_header = [col.strip() for col in header]
    if any(col == "" for col in cleaned_header):
        raise CatalogueValidationError(
            f"CSV header in '{rel_path}' contains an empty column name."
        )
    if len(set(cleaned_header)) != len(cleaned_header):
        raise CatalogueValidationError(
            f"CSV header in '{rel_path}' contains duplicate column names."
        )

    missing_cols = [col for col in required_columns if col not in cleaned_header]
    if missing_cols:
        raise CatalogueValidationError(
            f"CSV header in '{rel_path}' is missing required columns: {', '.join(missing_cols)}."
        )

    rows: list[dict[str, str]] = []
    try:
        for row_no, values in enumerate(reader, start=2):
            if len(values) != len(cleaned_header):
                raise CatalogueValidationError(
                    f"CSV row {row_no} in '{rel_path}' has {len(values)} columns, expected {len(cleaned_header)}."
                )
            rows.append(dict(zip(cleaned_header, values)))
    except csv.Error as exc:
        raise CatalogueValidationError(f"Malformed CSV row in '{rel_path}': {exc}") from exc

    if not rows:
        raise CatalogueValidationError(
            f"CSV file '{rel_path}' contains a header but 0 data rows."
        )
    return rows


def _require_non_empty_str(value: Any, ctx: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CatalogueValidationError(f"{ctx} must be a non-empty string.")
    return value


def _require_str(value: Any, ctx: str) -> str:
    if not isinstance(value, str):
        raise CatalogueValidationError(f"{ctx} must be a string.")
    return value


def _optional_str(value: Any, ctx: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise CatalogueValidationError(f"{ctx} must be a string or null.")
    return value


def _optional_date(value: Any, ctx: str) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise CatalogueValidationError(f"{ctx} must be an ISO date string or null.")
    try:
        if "T" in value:
            normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
            return datetime.fromisoformat(normalized).date()
        return date.fromisoformat(value)
    except ValueError as exc:
        raise CatalogueValidationError(
            f"{ctx} has invalid ISO date {value!r}."
        ) from exc


def _require_http_url(value: Any, ctx: str, *, allow_null: bool = False) -> str | None:
    if value is None and allow_null:
        return None
    if not isinstance(value, str) or not _HTTP_URL_PATTERN.match(value):
        raise CatalogueValidationError(
            f"{ctx} must be a valid http(s) URL"
            + (" or null." if allow_null else ".")
        )
    if any(ch.isspace() or ord(ch) < 32 for ch in value):
        raise CatalogueValidationError(f"{ctx} contains invalid whitespace or control characters.")
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise CatalogueValidationError(f"{ctx} has invalid http(s) URL {value!r}.")
    return value


def _application_url(value: Any, ctx: str, mode: CatalogueMode) -> str | None:
    value = _require_http_url(value, ctx, allow_null=True)
    if value is None or mode is CatalogueMode.SAMPLE or "\\" in value:
        return None
    try:
        url = urlparse(value)
        official = re.fullmatch(r"(?:[a-z0-9-]+\.)+(?:gov|nic)\.in", url.hostname or "")
        if url.scheme == "https" and official and url.port in (None, 443) and url.username is None:
            return value
    except ValueError:
        pass
    return None


def _require_str_tuple(value: Any, ctx: str, *, non_empty_items: bool = False) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise CatalogueValidationError(f"{ctx} must be an array of strings.")
    result: list[str] = []
    for idx, item in enumerate(value):
        if non_empty_items:
            result.append(_require_non_empty_str(item, f"{ctx}[{idx}]"))
        else:
            result.append(_require_str(item, f"{ctx}[{idx}]"))
    return tuple(result)


def _require_enum(enum_cls: type[Any], value: Any, ctx: str) -> Any:
    try:
        return enum_cls(value)
    except ValueError as exc:
        allowed = ", ".join(member.value for member in enum_cls)
        raise CatalogueValidationError(
            f"{ctx} has invalid value {value!r}; expected one of: {allowed}."
        ) from exc


def _require_language_map(value: Any, ctx: str) -> Mapping[str, str]:
    if not isinstance(value, dict):
        raise CatalogueValidationError(f"{ctx} must be a language map object.")
    for req_key in _REQUIRED_LANGUAGE_KEYS:
        if req_key not in value:
            raise CatalogueValidationError(
                f"{ctx} is missing required language key {req_key!r}."
            )
    normalized: dict[str, str] = {}
    for lang, text in value.items():
        if not isinstance(lang, str) or not isinstance(text, str):
            raise CatalogueValidationError(
                f"{ctx} must map language strings to string values."
            )
        normalized[lang] = text
    return MappingProxyType(normalized)


def _reject_fixture_id_in_real_mode(mode: CatalogueMode, record_id: str, ctx: str) -> None:
    if mode is CatalogueMode.REAL and record_id.strip().upper().startswith(_FIXTURE_ID_PREFIX):
        raise CatalogueValidationError(
            f"Fixture ID {record_id!r} in {ctx} is prohibited in real mode."
        )


def _register_unique_id(seen: set[str], record_id: str, entity_name: str, rel_path: str) -> None:
    if record_id in seen:
        raise CatalogueValidationError(
            f"Repeated {entity_name} ID {record_id!r} in '{rel_path}'."
        )
    seen.add(record_id)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def _adapt_rule_expression(raw: Any, ctx: str) -> RuleExpression:
    if not isinstance(raw, dict):
        raise CatalogueValidationError(f"{ctx} must be an object.")
    if "children" in raw:
        op = _require_enum(LogicalOp, raw.get("op"), f"{ctx}.op")
        children_raw = raw.get("children")
        if not isinstance(children_raw, list) or not children_raw:
            raise CatalogueValidationError(f"{ctx}.children must be a non-empty array.")
        children = tuple(
            _adapt_rule_expression(child, f"{ctx}.children[{idx}]")
            for idx, child in enumerate(children_raw)
        )
        return RuleGroup(op=op, children=children)

    for required_key in ("field", "op", "value", "unit", "period", "question_id"):
        if required_key not in raw:
            raise CatalogueValidationError(f"{ctx} is missing required field {required_key!r}.")

    field = _require_non_empty_str(raw["field"], f"{ctx}.field")
    op = _require_enum(ComparisonOp, raw["op"], f"{ctx}.op")
    unit = _optional_str(raw["unit"], f"{ctx}.unit")
    period = _optional_str(raw["period"], f"{ctx}.period")
    q_raw = raw["question_id"]
    question_id = None if q_raw is None else _require_non_empty_str(q_raw, f"{ctx}.question_id")

    raw_val = raw["value"]
    value: PredicateValue
    if op is ComparisonOp.IN:
        if not isinstance(raw_val, list) or not raw_val:
            raise CatalogueValidationError(
                f"{ctx}.value must be a non-empty array when op is 'in'."
            )
        for idx, item in enumerate(raw_val):
            if not _is_scalar(item):
                raise CatalogueValidationError(
                    f"{ctx}.value[{idx}] must be a scalar value."
                )
        value = tuple(raw_val)
    else:
        if not _is_scalar(raw_val):
            raise CatalogueValidationError(f"{ctx}.value must be a scalar value.")
        value = raw_val

    return RulePredicate(
        field=field,
        op=op,
        value=value,
        unit=unit,
        period=period,
        question_id=question_id,
    )


def _adapt_schemes(raw_items: list[dict[str, Any]], mode: CatalogueMode) -> tuple[SchemeRecord, ...]:
    required_keys = (
        "scheme_id",
        "official_name",
        "owner",
        "level",
        "summary",
        "eligibility_text",
        "apply_url",
        "checked_at",
        "review_status",
        "issues",
    )
    seen_ids: set[str] = set()
    records: list[SchemeRecord] = []

    for idx, item in enumerate(raw_items):
        ctx = f"{_SCHEMES_JSON}[{idx}]"
        for key in required_keys:
            if key not in item:
                raise CatalogueValidationError(f"{ctx} is missing required field {key!r}.")

        scheme_id = _require_non_empty_str(item["scheme_id"], f"{ctx}.scheme_id")
        _register_unique_id(seen_ids, scheme_id, "scheme", _SCHEMES_JSON)
        _reject_fixture_id_in_real_mode(mode, scheme_id, ctx)

        review_status = _require_enum(
            ReviewStatus, item["review_status"], f"{ctx}.review_status"
        )
        if mode is CatalogueMode.SAMPLE and review_status is not ReviewStatus.SAMPLE:
            raise CatalogueValidationError(
                f"{ctx} must have review_status='sample' in sample mode."
            )
        if mode is CatalogueMode.REAL and review_status is ReviewStatus.SAMPLE:
            raise CatalogueValidationError(
                f"{ctx} has review_status='sample', which is prohibited in real mode."
            )

        benefits_list: list[Benefit] = []
        if "benefits" in item:
            if not isinstance(item["benefits"], list):
                raise CatalogueValidationError(f"{ctx}.benefits must be an array.")
            for b_idx, b_item in enumerate(item["benefits"]):
                b_ctx = f"{ctx}.benefits[{b_idx}]"
                if not isinstance(b_item, dict):
                    raise CatalogueValidationError(f"{b_ctx} must be an object.")
                for b_key in ("label", "amount_inr", "period", "conditions"):
                    if b_key not in b_item:
                        raise CatalogueValidationError(f"{b_ctx} is missing {b_key!r}.")
                amount = b_item["amount_inr"]
                if amount is not None and (isinstance(amount, bool) or not isinstance(amount, (int, float))):
                    raise CatalogueValidationError(f"{b_ctx}.amount_inr must be a number or null.")
                benefits_list.append(
                    Benefit(
                        label=_optional_str(b_item["label"], f"{b_ctx}.label"),
                        amount_inr=float(amount) if amount is not None else None,
                        period=_optional_str(b_item["period"], f"{b_ctx}.period"),
                        conditions=_optional_str(b_item["conditions"], f"{b_ctx}.conditions"),
                    )
                )

        window: ApplicationWindow | None = None
        if "window" in item:
            w_raw = item["window"]
            w_ctx = f"{ctx}.window"
            if not isinstance(w_raw, dict):
                raise CatalogueValidationError(f"{w_ctx} must be an object.")
            for w_key in ("cycle", "status", "start", "end"):
                if w_key not in w_raw:
                    raise CatalogueValidationError(f"{w_ctx} is missing {w_key!r}.")
            window = ApplicationWindow(
                cycle=_optional_str(w_raw["cycle"], f"{w_ctx}.cycle"),
                status=_require_enum(WindowStatus, w_raw["status"], f"{w_ctx}.status"),
                start=_optional_date(w_raw["start"], f"{w_ctx}.start"),
                end=_optional_date(w_raw["end"], f"{w_ctx}.end"),
            )

        records.append(
            SchemeRecord(
                id=scheme_id,
                name=_optional_str(item["official_name"], f"{ctx}.official_name"),
                owner=_optional_str(item["owner"], f"{ctx}.owner"),
                level=_require_enum(SchemeLevel, item["level"], f"{ctx}.level"),
                summary=_optional_str(item["summary"], f"{ctx}.summary"),
                eligibility_text=_optional_str(
                    item["eligibility_text"], f"{ctx}.eligibility_text"
                ),
                apply_url=_application_url(
                    item["apply_url"], f"{ctx}.apply_url", mode
                ),
                checked_at=_optional_date(item["checked_at"], f"{ctx}.checked_at"),
                review_status=review_status,
                issues=_require_str_tuple(item["issues"], f"{ctx}.issues"),
                aliases=_require_str_tuple(item.get("aliases", []), f"{ctx}.aliases"),
                jurisdictions=_require_str_tuple(
                    item.get("jurisdictions", []), f"{ctx}.jurisdictions"
                ),
                categories=_require_str_tuple(
                    item.get("categories", []), f"{ctx}.categories"
                ),
                needs=_require_str_tuple(item.get("needs", []), f"{ctx}.needs"),
                rule_ids=_require_str_tuple(
                    item.get("rule_ids", []), f"{ctx}.rule_ids", non_empty_items=True
                ),
                document_ids=_require_str_tuple(
                    item.get("documents", []), f"{ctx}.documents", non_empty_items=True
                ),
                apply_steps=_require_str_tuple(
                    item.get("apply_steps", []), f"{ctx}.apply_steps"
                ),
                source_ids=_require_str_tuple(
                    item.get("source_ids", []), f"{ctx}.source_ids", non_empty_items=True
                ),
                benefits=tuple(benefits_list),
                window=window,
            )
        )

    scheme_ids = [record.id for record in records]
    if scheme_ids != sorted(scheme_ids):
        raise CatalogueValidationError(
            f"{_SCHEMES_JSON}: schemes must be sorted in ascending order by scheme_id."
        )
    return tuple(records)


def _adapt_rules(raw_items: list[dict[str, Any]], mode: CatalogueMode) -> tuple[EligibilityRule, ...]:
    seen_ids: set[str] = set()
    rules: list[EligibilityRule] = []
    for idx, item in enumerate(raw_items):
        ctx = f"{_RULES_JSON}[{idx}]"
        for key in ("rule_id", "scheme_id", "expression", "evidence_ids"):
            if key not in item:
                raise CatalogueValidationError(f"{ctx} is missing required field {key!r}.")
        rule_id = _require_non_empty_str(item["rule_id"], f"{ctx}.rule_id")
        _register_unique_id(seen_ids, rule_id, "rule", _RULES_JSON)
        _reject_fixture_id_in_real_mode(mode, rule_id, ctx)

        scheme_id = _require_non_empty_str(item["scheme_id"], f"{ctx}.scheme_id")
        _reject_fixture_id_in_real_mode(mode, scheme_id, ctx)

        expression = _adapt_rule_expression(item["expression"], f"{ctx}.expression")
        evidence_ids = _require_str_tuple(
            item["evidence_ids"], f"{ctx}.evidence_ids", non_empty_items=True
        )
        rules.append(
            EligibilityRule(
                id=rule_id,
                scheme_id=scheme_id,
                expression=expression,
                evidence_ids=evidence_ids,
            )
        )
    return tuple(rules)


def _adapt_checklists(
    raw_items: list[dict[str, Any]], mode: CatalogueMode
) -> tuple[ChecklistDocument, ...]:
    required_keys = (
        "document_id",
        "scheme_id",
        "label",
        "path",
        "requirement",
        "trigger_rule_id",
        "alternative_group",
        "evidence_ids",
    )
    seen_ids: set[str] = set()
    docs: list[ChecklistDocument] = []
    for idx, item in enumerate(raw_items):
        ctx = f"{_CHECKLISTS_JSON}[{idx}]"
        for key in required_keys:
            if key not in item:
                raise CatalogueValidationError(f"{ctx} is missing required field {key!r}.")

        doc_id = _require_non_empty_str(item["document_id"], f"{ctx}.document_id")
        _register_unique_id(seen_ids, doc_id, "document", _CHECKLISTS_JSON)
        _reject_fixture_id_in_real_mode(mode, doc_id, ctx)

        scheme_id = _require_non_empty_str(item["scheme_id"], f"{ctx}.scheme_id")
        _reject_fixture_id_in_real_mode(mode, scheme_id, ctx)

        trig_raw = item["trigger_rule_id"]
        trigger_rule_id = (
            None
            if trig_raw is None
            else _require_non_empty_str(trig_raw, f"{ctx}.trigger_rule_id")
        )
        alt_raw = item["alternative_group"]
        alternative_group = (
            None
            if alt_raw is None
            else _require_non_empty_str(alt_raw, f"{ctx}.alternative_group")
        )

        docs.append(
            ChecklistDocument(
                id=doc_id,
                scheme_id=scheme_id,
                label=_optional_str(item["label"], f"{ctx}.label"),
                path=_require_enum(ChecklistPath, item["path"], f"{ctx}.path"),
                requirement=_optional_str(item["requirement"], f"{ctx}.requirement"),
                trigger_rule_id=trigger_rule_id,
                alternative_group=alternative_group,
                evidence_ids=_require_str_tuple(
                    item["evidence_ids"], f"{ctx}.evidence_ids", non_empty_items=True
                ),
            )
        )
    return tuple(docs)


def _adapt_questions(raw_items: list[dict[str, Any]], mode: CatalogueMode) -> tuple[Question, ...]:
    seen_ids: set[str] = set()
    questions: list[Question] = []
    for idx, item in enumerate(raw_items):
        ctx = f"{_QUESTIONS_JSON}[{idx}]"
        for key in ("question_id", "field", "labels", "options", "why"):
            if key not in item:
                raise CatalogueValidationError(f"{ctx} is missing required field {key!r}.")

        question_id = _require_non_empty_str(item["question_id"], f"{ctx}.question_id")
        _register_unique_id(seen_ids, question_id, "question", _QUESTIONS_JSON)
        _reject_fixture_id_in_real_mode(mode, question_id, ctx)

        field = _require_non_empty_str(item["field"], f"{ctx}.field")
        labels = _require_language_map(item["labels"], f"{ctx}.labels")
        why = _require_language_map(item["why"], f"{ctx}.why")

        opts_raw = item["options"]
        if not isinstance(opts_raw, list):
            raise CatalogueValidationError(f"{ctx}.options must be an array.")
        seen_opt_ids: set[str] = set()
        options: list[QuestionOption] = []
        for o_idx, opt in enumerate(opts_raw):
            o_ctx = f"{ctx}.options[{o_idx}]"
            if not isinstance(opt, dict):
                raise CatalogueValidationError(f"{o_ctx} must be an object.")
            for o_key in ("id", "labels"):
                if o_key not in opt:
                    raise CatalogueValidationError(f"{o_ctx} is missing {o_key!r}.")
            opt_id = _require_non_empty_str(opt["id"], f"{o_ctx}.id")
            _register_unique_id(
                seen_opt_ids, opt_id, f"option for question {question_id!r}", _QUESTIONS_JSON
            )
            opt_labels = _require_language_map(opt["labels"], f"{o_ctx}.labels")
            options.append(QuestionOption(id=opt_id, labels=opt_labels))

        questions.append(
            Question(
                id=question_id,
                field=field,
                labels=labels,
                options=tuple(options),
                why=why,
            )
        )
    return tuple(questions)


def _adapt_sources_csv(
    raw_rows: list[dict[str, str]], mode: CatalogueMode
) -> tuple[SourceEntry, ...]:
    seen_ids: set[str] = set()
    sources: list[SourceEntry] = []
    for row_no, item in enumerate(raw_rows, start=2):
        ctx = f"{_SOURCES_CSV}:line {row_no}"
        source_id = _require_non_empty_str(item["source_id"], f"{ctx}.source_id")
        _register_unique_id(seen_ids, source_id, "source", _SOURCES_CSV)
        _reject_fixture_id_in_real_mode(mode, source_id, ctx)
        final_url = _require_http_url(item["final_url"], f"{ctx}.final_url")
        assert final_url is not None
        sources.append(SourceEntry(id=source_id, url=final_url))
    return tuple(sources)


def _adapt_evidence(raw_items: list[dict[str, Any]], mode: CatalogueMode) -> tuple[EvidenceItem, ...]:
    seen_ids: set[str] = set()
    evidence: list[EvidenceItem] = []
    for idx, item in enumerate(raw_items, start=1):
        ctx = f"{_EVIDENCE_JSONL}:line {idx}"
        for key in ("evidence_id", "scheme_id", "source_id", "field", "locator", "fact"):
            if key not in item:
                raise CatalogueValidationError(f"{ctx} is missing required field {key!r}.")
        ev_id = _require_non_empty_str(item["evidence_id"], f"{ctx}.evidence_id")
        _register_unique_id(seen_ids, ev_id, "evidence", _EVIDENCE_JSONL)
        _reject_fixture_id_in_real_mode(mode, ev_id, ctx)

        scheme_id = _require_non_empty_str(item["scheme_id"], f"{ctx}.scheme_id")
        _reject_fixture_id_in_real_mode(mode, scheme_id, ctx)
        source_id = _require_non_empty_str(item["source_id"], f"{ctx}.source_id")
        _reject_fixture_id_in_real_mode(mode, source_id, ctx)

        evidence.append(
            EvidenceItem(
                id=ev_id,
                scheme_id=scheme_id,
                source_id=source_id,
                field=_require_non_empty_str(item["field"], f"{ctx}.field"),
                locator=_require_str(item["locator"], f"{ctx}.locator"),
                fact=_require_str(item["fact"], f"{ctx}.fact"),
            )
        )
    return tuple(evidence)


def _adapt_retrieval(
    raw_items: list[dict[str, Any]], mode: CatalogueMode
) -> tuple[RetrievalEntry, ...]:
    seen_ids: set[str] = set()
    entries: list[RetrievalEntry] = []
    for idx, item in enumerate(raw_items, start=1):
        ctx = f"{_RETRIEVAL_JSONL}:line {idx}"
        for key in ("entry_id", "scheme_id", "language", "text"):
            if key not in item:
                raise CatalogueValidationError(f"{ctx} is missing required field {key!r}.")
        entry_id = _require_non_empty_str(item["entry_id"], f"{ctx}.entry_id")
        _register_unique_id(seen_ids, entry_id, "retrieval entry", _RETRIEVAL_JSONL)
        _reject_fixture_id_in_real_mode(mode, entry_id, ctx)

        scheme_id = _require_non_empty_str(item["scheme_id"], f"{ctx}.scheme_id")
        _reject_fixture_id_in_real_mode(mode, scheme_id, ctx)

        entries.append(
            RetrievalEntry(
                id=entry_id,
                scheme_id=scheme_id,
                language=_require_non_empty_str(item["language"], f"{ctx}.language"),
                text=_require_str(item["text"], f"{ctx}.text"),
            )
        )
    return tuple(entries)


def _iter_expression_predicates(expr: RuleExpression) -> list[RulePredicate]:
    if isinstance(expr, RuleGroup):
        preds: list[RulePredicate] = []
        for child in expr.children:
            preds.extend(_iter_expression_predicates(child))
        return preds
    return [expr]


def _validate_referential_integrity(
    schemes: tuple[SchemeRecord, ...],
    rules: tuple[EligibilityRule, ...],
    questions: tuple[Question, ...],
    checklists: tuple[ChecklistDocument, ...],
    sources: tuple[SourceEntry, ...],
    evidence: tuple[EvidenceItem, ...],
    retrieval_entries: tuple[RetrievalEntry, ...],
) -> None:
    scheme_ids = {s.id for s in schemes}
    rule_map = {r.id: r for r in rules}
    question_map = {q.id: q for q in questions}
    doc_map = {d.id: d for d in checklists}
    source_ids = {s.id for s in sources}
    evidence_map = {e.id: e for e in evidence}

    jurisdiction_evidence_sources: dict[str, set[str]] = {}
    for ev in evidence:
        if ev.scheme_id not in scheme_ids:
            raise CatalogueValidationError(
                f"Dangling reference in evidence {ev.id!r}: unknown scheme_id {ev.scheme_id!r}."
            )
        if ev.source_id not in source_ids:
            raise CatalogueValidationError(
                f"Dangling reference in evidence {ev.id!r}: unknown source_id {ev.source_id!r}."
            )
        if ev.field == "jurisdictions":
            jurisdiction_evidence_sources.setdefault(ev.scheme_id, set()).add(ev.source_id)

    for scheme in schemes:
        for rule_id in scheme.rule_ids:
            rule = rule_map.get(rule_id)
            if rule is None:
                raise CatalogueValidationError(
                    f"Dangling reference in scheme {scheme.id!r}: unknown rule_id {rule_id!r}."
                )
            if rule.scheme_id != scheme.id:
                raise CatalogueValidationError(
                    f"Rule {rule_id!r} belongs to {rule.scheme_id!r}, not {scheme.id!r}."
                )
        for doc_id in scheme.document_ids:
            doc = doc_map.get(doc_id)
            if doc is None:
                raise CatalogueValidationError(
                    f"Dangling reference in scheme {scheme.id!r}: unknown document {doc_id!r}."
                )
            if doc.scheme_id != scheme.id:
                raise CatalogueValidationError(
                    f"Document {doc_id!r} belongs to {doc.scheme_id!r}, not {scheme.id!r}."
                )
        for src_id in scheme.source_ids:
            if src_id not in source_ids:
                raise CatalogueValidationError(
                    f"Dangling reference in scheme {scheme.id!r}: unknown source_id {src_id!r}."
                )
        if "IN-ALL" in scheme.jurisdictions and scheme.review_status is not ReviewStatus.PENDING:
            ev_sources = jurisdiction_evidence_sources.get(scheme.id, set())
            if not ev_sources.intersection(scheme.source_ids):
                raise CatalogueValidationError(
                    f"Scheme {scheme.id!r}: IN-ALL requires jurisdictions evidence from a listed source."
                )

    for rule in rules:
        if rule.scheme_id not in scheme_ids:
            raise CatalogueValidationError(
                f"Dangling reference in rule {rule.id!r}: unknown scheme_id {rule.scheme_id!r}."
            )
        for ev_id in rule.evidence_ids:
            ev = evidence_map.get(ev_id)
            if ev is None:
                raise CatalogueValidationError(
                    f"Dangling reference in rule {rule.id!r}: unknown evidence_id {ev_id!r}."
                )
            if ev.scheme_id != rule.scheme_id:
                raise CatalogueValidationError(
                    f"Rule {rule.id!r}: evidence {ev_id!r} belongs to {ev.scheme_id!r}, not {rule.scheme_id!r}."
                )
        for pred in _iter_expression_predicates(rule.expression):
            if pred.question_id is not None:
                question = question_map.get(pred.question_id)
                if question is None:
                    raise CatalogueValidationError(
                        f"Dangling reference in rule {rule.id!r}: unknown question_id {pred.question_id!r}."
                    )
                if question.field != pred.field:
                    raise CatalogueValidationError(
                        f"Rule {rule.id!r}: field {pred.field!r} does not match question {pred.question_id!r} field {question.field!r}."
                    )

    for doc in checklists:
        if doc.scheme_id not in scheme_ids:
            raise CatalogueValidationError(
                f"Dangling reference in document {doc.id!r}: unknown scheme_id {doc.scheme_id!r}."
            )
        if doc.trigger_rule_id is not None:
            trig = rule_map.get(doc.trigger_rule_id)
            if trig is None:
                raise CatalogueValidationError(
                    f"Dangling reference in document {doc.id!r}: unknown trigger_rule_id {doc.trigger_rule_id!r}."
                )
            if trig.scheme_id != doc.scheme_id:
                raise CatalogueValidationError(
                    f"Document {doc.id!r}: trigger_rule_id {doc.trigger_rule_id!r} belongs to {trig.scheme_id!r}, not {doc.scheme_id!r}."
                )
        for ev_id in doc.evidence_ids:
            ev = evidence_map.get(ev_id)
            if ev is None:
                raise CatalogueValidationError(
                    f"Dangling reference in document {doc.id!r}: unknown evidence_id {ev_id!r}."
                )
            if ev.scheme_id != doc.scheme_id:
                raise CatalogueValidationError(
                    f"Document {doc.id!r}: evidence {ev_id!r} belongs to {ev.scheme_id!r}, not {doc.scheme_id!r}."
                )

    for entry in retrieval_entries:
        if entry.scheme_id not in scheme_ids:
            raise CatalogueValidationError(
                f"Dangling reference in retrieval entry {entry.id!r}: unknown scheme_id {entry.scheme_id!r}."
            )


def _compute_fingerprint(
    file_hashes: dict[str, str],
    record_counts: dict[str, int],
) -> str:
    manifest = [
        {
            "path": rel_path,
            "sha256": file_hashes[rel_path],
            "count": record_counts[rel_path],
        }
        for rel_path in APPROVED_RUNTIME_FILES
    ]
    encoded = json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_runtime_data(
    mode: CatalogueMode | str,
    project_root: Path | None = None,
) -> NormalizedCatalogueData:
    """Load, validate, and normalize all seven CONTRACT.md v1 runtime files."""
    resolved_mode = _normalize_mode(mode)
    base_root = (project_root or default_project_root()).resolve()
    if not base_root.exists() or not base_root.is_dir():
        raise CatalogueLoadError(
            f"Project root does not exist or is not a directory: {base_root}."
        )

    runtime_dir = _safe_resolve_under(base_root, _MODE_RUNTIME_DIRS[resolved_mode])
    if (
        resolved_mode is CatalogueMode.REAL
        and not runtime_dir.exists()
    ):
        generated_dir = _safe_resolve_under(base_root, _GENERATED_REAL_RUNTIME_DIR)
        if generated_dir.exists() and generated_dir.is_dir():
            runtime_dir = generated_dir
    if not runtime_dir.exists() or not runtime_dir.is_dir():
        raise CatalogueLoadError(
            f"Runtime directory for {resolved_mode.value} mode does not exist: {runtime_dir}."
        )

    raw_files: dict[str, bytes] = {}
    file_hashes: dict[str, str] = {}
    for rel_path in APPROVED_RUNTIME_FILES:
        raw_bytes, digest = _read_approved_bytes(runtime_dir, rel_path)
        raw_files[rel_path] = raw_bytes
        file_hashes[rel_path] = digest

    schemes_raw = _parse_json_array(raw_files[_SCHEMES_JSON], _SCHEMES_JSON)
    rules_raw = _parse_json_array(raw_files[_RULES_JSON], _RULES_JSON)
    checklists_raw = _parse_json_array(raw_files[_CHECKLISTS_JSON], _CHECKLISTS_JSON)
    questions_raw = _parse_json_array(raw_files[_QUESTIONS_JSON], _QUESTIONS_JSON)
    sources_raw = _parse_csv_with_header(
        raw_files[_SOURCES_CSV], _SOURCES_CSV, _REQUIRED_SOURCES_CSV_HEADER
    )
    evidence_raw = _parse_jsonl(raw_files[_EVIDENCE_JSONL], _EVIDENCE_JSONL)
    retrieval_raw = _parse_jsonl(raw_files[_RETRIEVAL_JSONL], _RETRIEVAL_JSONL)

    schemes = _adapt_schemes(schemes_raw, resolved_mode)
    rules = _adapt_rules(rules_raw, resolved_mode)
    checklists = _adapt_checklists(checklists_raw, resolved_mode)
    questions = _adapt_questions(questions_raw, resolved_mode)
    sources = _adapt_sources_csv(sources_raw, resolved_mode)
    evidence = _adapt_evidence(evidence_raw, resolved_mode)
    retrieval_entries = _adapt_retrieval(retrieval_raw, resolved_mode)

    _validate_referential_integrity(
        schemes=schemes,
        rules=rules,
        questions=questions,
        checklists=checklists,
        sources=sources,
        evidence=evidence,
        retrieval_entries=retrieval_entries,
    )

    record_counts = {
        _SCHEMES_JSON: len(schemes),
        _RULES_JSON: len(rules),
        _CHECKLISTS_JSON: len(checklists),
        _QUESTIONS_JSON: len(questions),
        _SOURCES_CSV: len(sources),
        _EVIDENCE_JSONL: len(evidence),
        _RETRIEVAL_JSONL: len(retrieval_entries),
    }
    fingerprint = _compute_fingerprint(file_hashes, record_counts)

    metadata = CatalogueMetadata(
        mode=resolved_mode,
        runtime_dir=runtime_dir,
        fingerprint=fingerprint,
        record_counts=record_counts,
    )
    return NormalizedCatalogueData(
        metadata=metadata,
        schemes=schemes,
        rules=rules,
        questions=questions,
        checklists=checklists,
        sources=sources,
        evidence=evidence,
        retrieval_entries=retrieval_entries,
    )

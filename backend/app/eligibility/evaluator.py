"""Pure, deterministic eligibility rule evaluator for LAABH.

This module performs zero I/O, never executes code stored in data, and cleanly
separates eligibility, intake window availability, residence certainty, document
readiness (including alternative proof groups), missing evidence, and
combination restrictions.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from datetime import date
from typing import Any

from app.catalogue.models import (
    ChecklistDocument,
    ChecklistPath,
    ComparisonOp,
    EligibilityRule,
    EvidenceItem,
    LogicalOp,
    ResolvedSchemeDetail,
    RuleExpression,
    RuleGroup,
    RulePredicate,
    SchemeRecord,
    SourceEntry,
    WindowStatus,
)
from app.eligibility.models import (
    AlternativeGroupResult,
    AnswerInput,
    AvailabilityResult,
    AvailabilityStatus,
    CombinationRestriction,
    CombinationRestrictionResult,
    ConditionReasonCode,
    ConditionResult,
    ConditionStatus,
    DateContext,
    DecisionLabel,
    DocumentCheckResult,
    EvaluationCounts,
    EvidenceReference,
    ExpressionNodeResult,
    FactAnswer,
    GroupSpec,
    OfficialReference,
    PredicateSpec,
    ReadinessResult,
    ReadinessStatus,
    ResidenceResult,
    RuleEvaluation,
    RuleException,
    RuleSpec,
    SchemeBundleEvaluationResult,
    SchemeEvaluationResult,
)

RECOGNIZED_UNITS: frozenset[str] = frozenset(
    {"INR", "years", "months", "days", "percent"}
)
RECOGNIZED_PERIODS: frozenset[str] = frozenset(
    {"year", "annual", "month", "week", "day", "one-time", "quarter", "semester", "cycle"}
)
PERIODIC_UNITS: frozenset[str] = frozenset({"INR"})
PERIODIC_FIELD_HINTS: tuple[str, ...] = (
    "income",
    "rent",
    "stipend",
    "salary",
    "allowance",
    "earnings",
    "fee",
    "expenditure",
)
RESIDENCE_FIELDS: frozenset[str] = frozenset(
    {"state", "domicile", "permanent_residence", "residence", "residence_state", "district", "ut"}
)
ALL_INDIA_MARKERS: frozenset[str] = frozenset({"IN-ALL", "All India"})

_NON_STACKING_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"cannot be combined with\s+([A-Za-z0-9_-]+)", re.IGNORECASE),
    re.compile(r"non[- ]stacking(?:\s+rule)?(?:\s+with)?\s+([A-Za-z0-9_-]+)", re.IGNORECASE),
    re.compile(r"overlap with\s+([A-Za-z0-9_-]+)", re.IGNORECASE),
)


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _safe_eq(left: Any, right: Any) -> bool:
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    if _is_number(left) and _is_number(right):
        return float(left) == float(right)
    return bool(left == right)


def _safe_in(left: Any, right: Any) -> bool:
    if not isinstance(right, (tuple, list, set, frozenset)):
        return False
    return any(_safe_eq(left, item) for item in right)


def _safe_lt(left: Any, right: Any) -> bool:
    return float(left) < float(right)


def _safe_lte(left: Any, right: Any) -> bool:
    return float(left) <= float(right)


def _safe_gt(left: Any, right: Any) -> bool:
    return float(left) > float(right)


def _safe_gte(left: Any, right: Any) -> bool:
    return float(left) >= float(right)


_ORDERED_OPS: dict[str, Callable[[Any, Any], bool]] = {
    ComparisonOp.LT.value: _safe_lt,
    ComparisonOp.LTE.value: _safe_lte,
    ComparisonOp.GT.value: _safe_gt,
    ComparisonOp.GTE.value: _safe_gte,
}

_SUPPORTED_LEAF_OPS: frozenset[str] = frozenset(
    {op.value for op in ComparisonOp}
)


def compare_integer_interval(
    interval: tuple[int | float, int | float], op: str, expected: Any,
) -> bool | None:
    """Return a decision only when every value in the bracket agrees."""
    lo, hi = interval
    if op in (ComparisonOp.EQ.value, ComparisonOp.IN.value):
        values = expected if isinstance(expected, tuple) else (expected,)
        if not all(_is_number(value) for value in values):
            return None
        covered = {value for value in values if lo <= value <= hi and value % 1 == 0}
        if not covered:
            return False
        return True if len(covered) == hi - lo + 1 else None
    if op not in _ORDERED_OPS or not _is_number(expected):
        return None
    compare = _ORDERED_OPS[op]
    low_matches, high_matches = compare(lo, expected), compare(hi, expected)
    return low_matches if low_matches == high_matches else None


def _dedupe_tuple(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def _coerce_answer(raw: AnswerInput) -> FactAnswer:
    if isinstance(raw, FactAnswer):
        return raw
    if isinstance(raw, Mapping) and "value" in raw:
        raw_as_of = raw.get("as_of")
        parsed_as_of = (
            date.fromisoformat(raw_as_of)
            if isinstance(raw_as_of, str)
            else raw_as_of
        )
        return FactAnswer(
            value=raw["value"],
            confirmed=bool(raw.get("confirmed", True)),
            unit=raw.get("unit"),
            period=raw.get("period"),
            subject=raw.get("subject"),
            as_of=parsed_as_of,
        )
    return FactAnswer(value=raw, confirmed=True)


def _is_empty_answer(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    if isinstance(value, (list, tuple, set, dict)) and len(value) == 0:
        return True
    return False


def _canonical_period(period: str) -> str:
    return "year" if period == "annual" else period


def _requires_period(field: str, unit: str | None) -> bool:
    if unit in PERIODIC_UNITS:
        return True
    lowered = field.lower()
    return any(hint in lowered for hint in PERIODIC_FIELD_HINTS)


def _build_evidence_context(
    evidence_ids: tuple[str, ...],
    evidence_map: Mapping[str, EvidenceItem] | None,
    source_map: Mapping[str, SourceEntry],
) -> tuple[
    tuple[EvidenceReference, ...],
    tuple[OfficialReference, ...],
    tuple[str, ...],
]:
    if evidence_map is None:
        return (), (), ()

    refs: list[EvidenceReference] = []
    official_refs: list[OfficialReference] = []
    missing_ids: list[str] = []

    for eid in evidence_ids:
        item = evidence_map.get(eid)
        if item is None:
            missing_ids.append(eid)
            continue
        source = source_map.get(item.source_id)
        url = source.url if source is not None else None
        ev_ref = EvidenceReference(
            evidence_id=item.id,
            scheme_id=item.scheme_id,
            source_id=item.source_id,
            field=item.field,
            locator=item.locator,
            fact=item.fact,
            url=url,
        )
        refs.append(ev_ref)
        official_refs.append(ev_ref.to_official_reference())

    return tuple(refs), tuple(official_refs), tuple(missing_ids)


def _coerce_rule_spec(rule: EligibilityRule | RuleSpec | Mapping[str, Any]) -> RuleSpec:
    if isinstance(rule, RuleSpec):
        return rule
    if isinstance(rule, EligibilityRule):
        return RuleSpec(
            id=rule.id,
            scheme_id=rule.scheme_id,
            expression=rule.expression,
            evidence_ids=rule.evidence_ids,
        )
    if isinstance(rule, Mapping):
        raw_date_ctx = rule.get("date_context")
        date_ctx = raw_date_ctx if isinstance(raw_date_ctx, DateContext) else None
        if date_ctx is None and isinstance(raw_date_ctx, Mapping):
            date_ctx = DateContext(
                as_of=_parse_optional_date(raw_date_ctx.get("as_of")),
                effective_from=_parse_optional_date(raw_date_ctx.get("effective_from")),
                effective_to=_parse_optional_date(raw_date_ctx.get("effective_to")),
            )
        raw_exceptions = rule.get("exceptions") or ()
        exceptions = tuple(raw_exceptions) if isinstance(raw_exceptions, (list, tuple)) else (raw_exceptions,)
        return RuleSpec(
            id=str(rule["rule_id"]),
            scheme_id=str(rule["scheme_id"]),
            expression=rule["expression"],
            evidence_ids=tuple(rule.get("evidence_ids", ())),
            subject=rule.get("subject"),
            exceptions=exceptions,
            date_context=date_ctx,
        )
    raise TypeError(f"Unsupported rule type: {type(rule).__name__}")


def _parse_optional_date(value: Any) -> date | None:
    if value is None or isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    return None


def _normalize_exception(exc: Any) -> RuleException:
    if isinstance(exc, RuleException):
        return exc
    if isinstance(exc, Mapping):
        return RuleException(
            id=exc.get("id"),
            description=str(exc.get("description", exc)),
            condition=exc.get("condition"),
            effect=str(exc.get("effect", "manual_review")),
        )
    return RuleException(description=str(exc), condition=None, effect="manual_review")


def _exception_texts(exceptions: Sequence[Any]) -> tuple[str, ...]:
    return tuple(_normalize_exception(exc).description for exc in exceptions)


def _evaluate_exceptions(
    exceptions: Sequence[Any],
    *,
    rule_id: str,
    evidence_ids: tuple[str, ...],
    evidence_refs: tuple[EvidenceReference, ...],
    official_refs: tuple[OfficialReference, ...],
    answers: Mapping[str, AnswerInput],
    as_of: date | None,
    inherited_subject: str | None,
) -> tuple[str, str] | None:
    """Return ('fail'|'unknown', description) if an exception blocks or needs review."""
    for raw_exc in exceptions:
        exc = _normalize_exception(raw_exc)
        if exc.condition is None:
            return ("unknown", exc.description)

        cond_node = _evaluate_node(
            exc.condition,
            rule_id=rule_id,
            evidence_ids=evidence_ids,
            evidence_refs=evidence_refs,
            official_refs=official_refs,
            answers=answers,
            as_of=as_of,
            inherited_subject=inherited_subject,
            inherited_date_context=None,
            inherited_exceptions=(),
        )
        if cond_node.status is ConditionStatus.FAIL:
            continue
        if cond_node.status is ConditionStatus.UNKNOWN:
            return ("unknown", exc.description)
        if exc.effect == "exclude":
            return ("fail", exc.description)
        return ("unknown", exc.description)
    return None


def _merge_date_context(
    as_of: date | None,
    rule_ctx: DateContext | None,
    node_ctx: DateContext | None,
) -> DateContext | None:
    effective_as_of = as_of
    if node_ctx is not None and node_ctx.as_of is not None:
        effective_as_of = node_ctx.as_of
    elif rule_ctx is not None and rule_ctx.as_of is not None:
        effective_as_of = rule_ctx.as_of

    eff_from = (
        node_ctx.effective_from
        if node_ctx and node_ctx.effective_from is not None
        else (rule_ctx.effective_from if rule_ctx else None)
    )
    eff_to = (
        node_ctx.effective_to
        if node_ctx and node_ctx.effective_to is not None
        else (rule_ctx.effective_to if rule_ctx else None)
    )

    if effective_as_of is None and eff_from is None and eff_to is None:
        return None
    return DateContext(
        as_of=effective_as_of,
        effective_from=eff_from,
        effective_to=eff_to,
    )


def _extract_predicate_fields(
    node: RulePredicate | PredicateSpec | Mapping[str, Any],
) -> tuple[
    str,
    str,
    Any,
    str | None,
    str | None,
    str | None,
    str | None,
    tuple[Any, ...],
    DateContext | None,
]:
    if isinstance(node, RulePredicate):
        return (
            node.field,
            node.op.value,
            node.value,
            node.unit,
            node.period,
            node.question_id,
            None,
            (),
            None,
        )
    if isinstance(node, PredicateSpec):
        op_str = node.op.value if isinstance(node.op, ComparisonOp) else str(node.op)
        return (
            node.field,
            op_str,
            node.value,
            node.unit,
            node.period,
            node.question_id,
            node.subject,
            node.exceptions,
            node.date_context,
        )
    # Raw dict expression
    op_raw = node.get("op", "")
    op_str = op_raw.value if isinstance(op_raw, ComparisonOp) else str(op_raw)
    raw_exc = node.get("exceptions") or ()
    exceptions = tuple(raw_exc) if isinstance(raw_exc, (list, tuple)) else (raw_exc,)
    raw_ctx = node.get("date_context")
    date_ctx: DateContext | None = raw_ctx if isinstance(raw_ctx, DateContext) else None
    if date_ctx is None and isinstance(raw_ctx, Mapping):
        date_ctx = DateContext(
            as_of=_parse_optional_date(raw_ctx.get("as_of")),
            effective_from=_parse_optional_date(raw_ctx.get("effective_from")),
            effective_to=_parse_optional_date(raw_ctx.get("effective_to")),
        )
    return (
        str(node.get("field", "")),
        op_str,
        node.get("value"),
        node.get("unit"),
        node.get("period"),
        node.get("question_id"),
        node.get("subject"),
        exceptions,
        date_ctx,
    )


def _evaluate_predicate(
    node: RulePredicate | PredicateSpec | Mapping[str, Any],
    *,
    rule_id: str,
    evidence_ids: tuple[str, ...],
    evidence_refs: tuple[EvidenceReference, ...],
    official_refs: tuple[OfficialReference, ...],
    answers: Mapping[str, AnswerInput],
    as_of: date | None,
    inherited_subject: str | None,
    inherited_date_context: DateContext | None,
    inherited_exceptions: tuple[Any, ...],
) -> ExpressionNodeResult:
    (
        field,
        op_str,
        expected_value,
        unit,
        period,
        question_id,
        pred_subject,
        pred_exceptions,
        pred_date_ctx,
    ) = _extract_predicate_fields(node)

    subject = pred_subject if pred_subject is not None else inherited_subject
    combined_exceptions = tuple(inherited_exceptions) + tuple(pred_exceptions)
    exc_texts = _exception_texts(combined_exceptions)
    date_ctx = _merge_date_context(as_of, inherited_date_context, pred_date_ctx)

    raw_answer = answers.get(field) if field in answers else None
    observed_answer = _coerce_answer(raw_answer) if raw_answer is not None else None
    observed_value = observed_answer.value if observed_answer is not None else None

    def _make_leaf(
        status: ConditionStatus,
        reason: str,
        reason_code: ConditionReasonCode,
        *,
        missing_field: str | None = None,
        manual_review_required: bool = False,
    ) -> ExpressionNodeResult:
        cond = ConditionResult(
            rule_id=rule_id,
            field=field or "<unknown>",
            op=op_str,
            expected_value=expected_value,
            observed_value=observed_value,
            status=status,
            reason=reason,
            reason_code=reason_code,
            evidence_ids=evidence_ids,
            missing_field=missing_field,
            question_id=question_id,
            subject=subject,
            unit=unit,
            period=period,
            exceptions=exc_texts,
            date_context=date_ctx,
            manual_review_required=manual_review_required,
            evidence=evidence_refs,
            official_references=official_refs,
        )
        return ExpressionNodeResult(
            node_type="predicate",
            op=op_str,
            status=status,
            reason=reason,
            reason_code=reason_code,
            manual_review_required=manual_review_required,
            children=(),
            condition=cond,
        )

    # 1. Unsupported operator check (never execute code stored in data).
    if op_str not in _SUPPORTED_LEAF_OPS:
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Unsupported operator {op_str!r} on field {field!r}; manual review required.",
            ConditionReasonCode.UNSUPPORTED_OPERATOR,
            manual_review_required=True,
        )

    # 2. Unhandled/unresolved exceptions require manual review.
    if combined_exceptions:
        exc_outcome = _evaluate_exceptions(
            combined_exceptions,
            rule_id=rule_id,
            evidence_ids=evidence_ids,
            evidence_refs=evidence_refs,
            official_refs=official_refs,
            answers=answers,
            as_of=as_of,
            inherited_subject=subject,
        )
        if exc_outcome is not None:
            outcome_kind, exc_desc = exc_outcome
            if outcome_kind == "fail":
                return _make_leaf(
                    ConditionStatus.FAIL,
                    f"Excluded by exception clause on {field!r}: {exc_desc}",
                    ConditionReasonCode.UNHANDLED_EXCEPTION,
                    manual_review_required=False,
                )
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Unresolved exception on {field!r}: {exc_desc}; official review needed.",
                ConditionReasonCode.UNHANDLED_EXCEPTION,
                manual_review_required=True,
            )

    # 3. Date context bounds on rule/predicate (when explicit effective_from/to exist).
    if date_ctx is not None and (
        date_ctx.effective_from is not None or date_ctx.effective_to is not None
    ):
        if date_ctx.as_of is None:
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Date context required to evaluate {field!r}; as_of date is missing.",
                ConditionReasonCode.OUTSIDE_DATE_CONTEXT,
                manual_review_required=True,
            )
        if (
            date_ctx.effective_from is not None
            and date_ctx.as_of < date_ctx.effective_from
        ) or (
            date_ctx.effective_to is not None
            and date_ctx.as_of > date_ctx.effective_to
        ):
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Rule for {field!r} is outside its effective date context as of {date_ctx.as_of.isoformat()}.",
                ConditionReasonCode.OUTSIDE_DATE_CONTEXT,
                manual_review_required=True,
            )

    # 4. Unit validation on the rule predicate.
    if unit is not None and unit not in RECOGNIZED_UNITS:
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Unrecognized unit {unit!r} for {field!r}; manual review required.",
            ConditionReasonCode.UNRECOGNIZED_UNIT,
            manual_review_required=True,
        )

    # 5. Period validation on the rule predicate.
    if period is not None and period not in RECOGNIZED_PERIODS:
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Unrecognized period {period!r} for {field!r}; manual review required.",
            ConditionReasonCode.UNRECOGNIZED_PERIOD,
            manual_review_required=True,
        )
    if _requires_period(field, unit) and period is None:
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Missing period for {field!r} ({unit or 'periodic'} limit); official review needed.",
            ConditionReasonCode.MISSING_PERIOD,
            manual_review_required=True,
        )

    # 6. Confirmed answer presence check.
    if observed_answer is None:
        is_residence = field in RESIDENCE_FIELDS
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            (
                f"Unknown residence/domicile for {field!r}."
                if is_residence
                else f"Missing confirmed answer for {field!r}."
            ),
            (
                ConditionReasonCode.UNKNOWN_RESIDENCE
                if is_residence
                else ConditionReasonCode.MISSING_ANSWER
            ),
            missing_field=field,
        )

    if not observed_answer.confirmed:
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Answer for {field!r} is unconfirmed; confirmation required.",
            ConditionReasonCode.UNCONFIRMED_ANSWER,
            missing_field=field,
        )

    if _is_empty_answer(observed_value):
        is_residence = field in RESIDENCE_FIELDS
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            (
                f"Unknown residence/domicile for {field!r}."
                if is_residence
                else f"Empty answer for {field!r} cannot establish eligibility."
            ),
            (
                ConditionReasonCode.UNKNOWN_RESIDENCE
                if is_residence
                else ConditionReasonCode.MISSING_ANSWER
            ),
            missing_field=field,
        )

    # 7. Subject, unit, and period consistency checks against structured FactAnswer.
    if (
        subject is not None
        and observed_answer.subject is not None
        and observed_answer.subject != subject
    ):
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Subject mismatch for {field!r}: rule expects {subject!r}, answer is for {observed_answer.subject!r}.",
            ConditionReasonCode.SUBJECT_MISMATCH,
        )

    if observed_answer.unit is not None:
        if observed_answer.unit not in RECOGNIZED_UNITS:
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Unrecognized answer unit {observed_answer.unit!r} for {field!r}.",
                ConditionReasonCode.UNRECOGNIZED_UNIT,
                manual_review_required=True,
            )
        if unit != observed_answer.unit:
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Unit mismatch for {field!r}: rule uses {unit!r}, answer uses {observed_answer.unit!r}.",
                ConditionReasonCode.UNIT_MISMATCH,
            )

    if observed_answer.period is not None:
        if observed_answer.period not in RECOGNIZED_PERIODS:
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Unrecognized answer period {observed_answer.period!r} for {field!r}.",
                ConditionReasonCode.UNRECOGNIZED_PERIOD,
                manual_review_required=True,
            )
        if period is None or _canonical_period(period) != _canonical_period(observed_answer.period):
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Period mismatch for {field!r}: rule uses {period!r}, answer uses {observed_answer.period!r}.",
                ConditionReasonCode.PERIOD_MISMATCH,
            )
    elif isinstance(raw_answer, (FactAnswer, Mapping)) and period is not None:
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Missing period on structured answer for {field!r}; expected {period!r}.",
            ConditionReasonCode.MISSING_PERIOD,
            missing_field=field,
        )

    # 8. Safe operator evaluation.
    if observed_answer.integer_interval is not None:
        passed = compare_integer_interval(observed_answer.integer_interval, op_str, expected_value)
        lo, hi = observed_answer.integer_interval
        observed_value = f"bracket {lo:,.0f} and above" if math.isinf(hi) else f"bracket {lo:,.0f}–{hi:,.0f}"
        if passed is None:
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"The selected {observed_value} cannot establish this condition for {field!r}.",
                ConditionReasonCode.TYPE_MISMATCH,
            )
    elif op_str == ComparisonOp.EQ.value:
        passed = _safe_eq(observed_value, expected_value)
    elif op_str == ComparisonOp.IN.value:
        if not isinstance(expected_value, (tuple, list)) or len(expected_value) == 0:
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Invalid target list for 'in' operator on {field!r}; manual review required.",
                ConditionReasonCode.UNSUPPORTED_OPERATOR,
                manual_review_required=True,
            )
        passed = _safe_in(observed_value, expected_value)
    elif op_str in _ORDERED_OPS:
        if not _is_number(observed_value) or not _is_number(expected_value):
            return _make_leaf(
                ConditionStatus.UNKNOWN,
                f"Cannot apply numeric operator {op_str!r} on {field!r} with value {observed_value!r}.",
                ConditionReasonCode.TYPE_MISMATCH,
            )
        passed = _ORDERED_OPS[op_str](observed_value, expected_value)
    else:  # pragma: no cover - guarded by _SUPPORTED_LEAF_OPS above
        return _make_leaf(
            ConditionStatus.UNKNOWN,
            f"Unsupported operator {op_str!r} on field {field!r}; manual review required.",
            ConditionReasonCode.UNSUPPORTED_OPERATOR,
            manual_review_required=True,
        )

    unit_suffix = f" {unit}" if unit else ""
    period_suffix = f"/{period}" if period else ""
    if passed:
        return _make_leaf(
            ConditionStatus.PASS,
            f"{field} ({observed_value}{unit_suffix}{period_suffix}) satisfies {op_str} {expected_value}{unit_suffix}{period_suffix}.",
            ConditionReasonCode.MATCHED,
        )
    return _make_leaf(
        ConditionStatus.FAIL,
        f"{field} ({observed_value}{unit_suffix}{period_suffix}) does not satisfy {op_str} {expected_value}{unit_suffix}{period_suffix}.",
        ConditionReasonCode.NOT_MATCHED,
    )


def _evaluate_group(
    node: RuleGroup | GroupSpec | Mapping[str, Any],
    *,
    rule_id: str,
    evidence_ids: tuple[str, ...],
    evidence_refs: tuple[EvidenceReference, ...],
    official_refs: tuple[OfficialReference, ...],
    answers: Mapping[str, AnswerInput],
    as_of: date | None,
    inherited_subject: str | None,
    inherited_date_context: DateContext | None,
    inherited_exceptions: tuple[Any, ...],
) -> ExpressionNodeResult:
    if isinstance(node, RuleGroup):
        op_str = node.op.value
        children_raw = node.children
        group_exceptions: tuple[Any, ...] = ()
    elif isinstance(node, GroupSpec):
        op_str = node.op.value if isinstance(node.op, LogicalOp) else str(node.op)
        children_raw = node.children
        group_exceptions = node.exceptions
    else:
        op_raw = node.get("op", "")
        op_str = op_raw.value if isinstance(op_raw, LogicalOp) else str(op_raw)
        raw_children = node.get("children")
        children_raw = tuple(raw_children) if isinstance(raw_children, (list, tuple)) else ()
        raw_exc = node.get("exceptions") or ()
        group_exceptions = tuple(raw_exc) if isinstance(raw_exc, (list, tuple)) else (raw_exc,)

    combined_exceptions = tuple(inherited_exceptions) + tuple(group_exceptions)

    def _group_unresolved_leaf(
        reason: str,
        reason_code: ConditionReasonCode,
        *,
        status: ConditionStatus = ConditionStatus.UNKNOWN,
        manual_review: bool = True,
    ) -> ExpressionNodeResult:
        cond = ConditionResult(
            rule_id=rule_id,
            field="*",
            op=op_str,
            expected_value=None,
            observed_value=None,
            status=status,
            reason=reason,
            reason_code=reason_code,
            evidence_ids=evidence_ids,
            subject=inherited_subject,
            exceptions=_exception_texts(combined_exceptions),
            date_context=inherited_date_context,
            manual_review_required=manual_review,
            evidence=evidence_refs,
            official_references=official_refs,
        )
        return ExpressionNodeResult(
            node_type="group",
            op=op_str,
            status=status,
            reason=reason,
            reason_code=reason_code,
            manual_review_required=manual_review,
            children=(),
            condition=cond,
        )

    if op_str not in {op.value for op in LogicalOp}:
        return _group_unresolved_leaf(
            f"Unsupported group operator {op_str!r}; manual review required.",
            ConditionReasonCode.UNSUPPORTED_OPERATOR,
        )

    if not children_raw:
        return _group_unresolved_leaf(
            f"Empty {op_str!r} group cannot establish eligibility.",
            ConditionReasonCode.EMPTY_GROUP,
        )

    child_results = tuple(
        _evaluate_node(
            child,
            rule_id=rule_id,
            evidence_ids=evidence_ids,
            evidence_refs=evidence_refs,
            official_refs=official_refs,
            answers=answers,
            as_of=as_of,
            inherited_subject=inherited_subject,
            inherited_date_context=inherited_date_context,
            inherited_exceptions=combined_exceptions,
        )
        for child in children_raw
    )
    statuses = [child.status for child in child_results]
    any_manual_review = any(child.manual_review_required for child in child_results)

    if op_str == LogicalOp.ALL.value:
        if ConditionStatus.FAIL in statuses:
            return ExpressionNodeResult(
                node_type="group",
                op=op_str,
                status=ConditionStatus.FAIL,
                reason="At least one required condition in 'all' group failed.",
                reason_code=ConditionReasonCode.GROUP_RESOLVED,
                manual_review_required=any_manual_review,
                children=child_results,
            )
        if all(status is ConditionStatus.PASS for status in statuses):
            return ExpressionNodeResult(
                node_type="group",
                op=op_str,
                status=ConditionStatus.PASS,
                reason="All conditions in 'all' group passed.",
                reason_code=ConditionReasonCode.GROUP_RESOLVED,
                manual_review_required=False,
                children=child_results,
            )
        return ExpressionNodeResult(
            node_type="group",
            op=op_str,
            status=ConditionStatus.UNKNOWN,
            reason="One or more conditions in 'all' group remain unknown.",
            reason_code=ConditionReasonCode.GROUP_UNRESOLVED,
            manual_review_required=any_manual_review,
            children=child_results,
        )

    if op_str == LogicalOp.ANY.value:
        if ConditionStatus.PASS in statuses:
            return ExpressionNodeResult(
                node_type="group",
                op=op_str,
                status=ConditionStatus.PASS,
                reason="At least one alternative in 'any' group passed.",
                reason_code=ConditionReasonCode.GROUP_RESOLVED,
                manual_review_required=False,
                children=child_results,
            )
        if all(status is ConditionStatus.FAIL for status in statuses):
            return ExpressionNodeResult(
                node_type="group",
                op=op_str,
                status=ConditionStatus.FAIL,
                reason="All alternatives in 'any' group failed.",
                reason_code=ConditionReasonCode.GROUP_RESOLVED,
                manual_review_required=any_manual_review,
                children=child_results,
            )
        return ExpressionNodeResult(
            node_type="group",
            op=op_str,
            status=ConditionStatus.UNKNOWN,
            reason="No alternative in 'any' group passed and at least one remains unknown.",
            reason_code=ConditionReasonCode.GROUP_UNRESOLVED,
            manual_review_required=any_manual_review,
            children=child_results,
        )

    # LogicalOp.NONE: three-valued negation of ANY (NOR).
    if ConditionStatus.PASS in statuses:
        return ExpressionNodeResult(
            node_type="group",
            op=op_str,
            status=ConditionStatus.FAIL,
            reason="An excluded condition in 'none' group matched.",
            reason_code=ConditionReasonCode.GROUP_RESOLVED,
            manual_review_required=any_manual_review,
            children=child_results,
        )
    if all(status is ConditionStatus.FAIL for status in statuses):
        return ExpressionNodeResult(
            node_type="group",
            op=op_str,
            status=ConditionStatus.PASS,
            reason="Every excluded condition in 'none' group failed.",
            reason_code=ConditionReasonCode.GROUP_RESOLVED,
            manual_review_required=False,
            children=child_results,
        )
    return ExpressionNodeResult(
        node_type="group",
        op=op_str,
        status=ConditionStatus.UNKNOWN,
        reason="An excluded condition in 'none' group remains unknown.",
        reason_code=ConditionReasonCode.GROUP_UNRESOLVED,
        manual_review_required=any_manual_review,
        children=child_results,
    )


def _evaluate_node(
    node: RuleExpression | GroupSpec | PredicateSpec | Mapping[str, Any],
    *,
    rule_id: str,
    evidence_ids: tuple[str, ...],
    evidence_refs: tuple[EvidenceReference, ...],
    official_refs: tuple[OfficialReference, ...],
    answers: Mapping[str, AnswerInput],
    as_of: date | None,
    inherited_subject: str | None,
    inherited_date_context: DateContext | None,
    inherited_exceptions: tuple[Any, ...],
) -> ExpressionNodeResult:
    is_group = (
        isinstance(node, (RuleGroup, GroupSpec))
        or (isinstance(node, Mapping) and "children" in node)
    )
    if is_group:
        return _evaluate_group(
            node,
            rule_id=rule_id,
            evidence_ids=evidence_ids,
            evidence_refs=evidence_refs,
            official_refs=official_refs,
            answers=answers,
            as_of=as_of,
            inherited_subject=inherited_subject,
            inherited_date_context=inherited_date_context,
            inherited_exceptions=inherited_exceptions,
        )
    return _evaluate_predicate(
        node,
        rule_id=rule_id,
        evidence_ids=evidence_ids,
        evidence_refs=evidence_refs,
        official_refs=official_refs,
        answers=answers,
        as_of=as_of,
        inherited_subject=inherited_subject,
        inherited_date_context=inherited_date_context,
        inherited_exceptions=inherited_exceptions,
    )


def _collect_conditions(node: ExpressionNodeResult) -> list[ConditionResult]:
    items: list[ConditionResult] = []
    if node.condition is not None:
        items.append(node.condition)
    for child in node.children:
        items.extend(_collect_conditions(child))
    return items


def evaluate_expression(
    expression: RuleExpression | GroupSpec | PredicateSpec | Mapping[str, Any],
    answers: Mapping[str, AnswerInput],
    *,
    rule_id: str = "UNSPECIFIED",
    evidence_ids: tuple[str, ...] = (),
    evidence_map: Mapping[str, EvidenceItem] | None = None,
    source_map: Mapping[str, SourceEntry] | None = None,
    as_of: date | None = None,
    subject: str | None = None,
    date_context: DateContext | None = None,
    exceptions: tuple[Any, ...] = (),
) -> ExpressionNodeResult:
    """Evaluate a standalone expression tree with Kleene 3-valued logic."""
    refs, official_refs, _ = _build_evidence_context(
        evidence_ids, evidence_map, source_map or {}
    )
    return _evaluate_node(
        expression,
        rule_id=rule_id,
        evidence_ids=evidence_ids,
        evidence_refs=refs,
        official_refs=official_refs,
        answers=answers,
        as_of=as_of,
        inherited_subject=subject,
        inherited_date_context=date_context,
        inherited_exceptions=exceptions,
    )


def evaluate_rule(
    rule: EligibilityRule | RuleSpec | Mapping[str, Any],
    answers: Mapping[str, AnswerInput],
    *,
    evidence_map: Mapping[str, EvidenceItem] | None = None,
    source_map: Mapping[str, SourceEntry] | None = None,
    as_of: date | None = None,
) -> RuleEvaluation:
    """Evaluate a single eligibility rule while preserving context and provenance."""
    spec = _coerce_rule_spec(rule)
    effective_date_ctx = _merge_date_context(as_of, spec.date_context, None)
    refs, official_refs, missing_evidence_ids = _build_evidence_context(
        spec.evidence_ids, evidence_map, source_map or {}
    )

    expr_result = _evaluate_node(
        spec.expression,
        rule_id=spec.id,
        evidence_ids=spec.evidence_ids,
        evidence_refs=refs,
        official_refs=official_refs,
        answers=answers,
        as_of=effective_date_ctx.as_of if effective_date_ctx else as_of,
        inherited_subject=spec.subject,
        inherited_date_context=effective_date_ctx,
        inherited_exceptions=spec.exceptions,
    )

    conditions = tuple(_collect_conditions(expr_result))
    unresolved = tuple(
        cond
        for cond in conditions
        if cond.status is ConditionStatus.UNKNOWN or cond.manual_review_required
    )
    missing_fields = _dedupe_tuple(
        cond.missing_field for cond in conditions if cond.missing_field is not None
    )
    missing_qids = _dedupe_tuple(
        cond.question_id
        for cond in conditions
        if cond.missing_field is not None and cond.question_id is not None
    )

    review_reasons_list: list[str] = []
    if len(spec.evidence_ids) == 0 or missing_evidence_ids:
        review_reasons_list.append("missing_evidence")
    for cond in conditions:
        if cond.manual_review_required:
            review_reasons_list.append(cond.reason_code.value)
    review_reasons = _dedupe_tuple(review_reasons_list)

    manual_review_required = bool(
        expr_result.manual_review_required
        or any(cond.manual_review_required for cond in conditions)
        or len(spec.evidence_ids) == 0
        or missing_evidence_ids
    )

    if expr_result.status is ConditionStatus.FAIL:
        decision = DecisionLabel.CRITERION_NOT_MET
    elif manual_review_required:
        decision = DecisionLabel.OFFICIAL_REVIEW_NEEDED
    elif expr_result.status is ConditionStatus.UNKNOWN:
        decision = DecisionLabel.MORE_INFO_NEEDED
    else:
        decision = DecisionLabel.POTENTIAL_MATCH

    return RuleEvaluation(
        rule_id=spec.id,
        scheme_id=spec.scheme_id,
        status=expr_result.status,
        decision=decision,
        reason=expr_result.reason,
        evidence_ids=spec.evidence_ids,
        missing_evidence_ids=missing_evidence_ids,
        evidence=refs,
        official_references=official_refs,
        missing_fields=missing_fields,
        missing_question_ids=missing_qids,
        manual_review_required=manual_review_required,
        review_reasons=review_reasons,
        expression_result=expr_result,
        conditions=conditions,
        unresolved_conditions=unresolved,
        subject=spec.subject,
        exceptions=_exception_texts(spec.exceptions),
        date_context=effective_date_ctx,
    )


def evaluate_availability(
    scheme: SchemeRecord,
    *,
    as_of: date | None = None,
    evidence_map: Mapping[str, EvidenceItem] | None = None,
) -> AvailabilityResult:
    """Assess intake window availability strictly separately from eligibility."""
    window_ev_ids = tuple(
        ev.id
        for ev in (evidence_map or {}).values()
        if ev.scheme_id == scheme.id and ev.field == "window"
    )
    window = scheme.window
    if window is None:
        return AvailabilityResult(
            status=AvailabilityStatus.UNKNOWN,
            is_available=None,
            expired=False,
            cycle=None,
            start=None,
            end=None,
            as_of=as_of,
            reason="Application window metadata is unavailable.",
            evidence_ids=window_ev_ids,
        )

    if window.status is WindowStatus.CLOSED or (
        window.end is not None and as_of is not None and as_of > window.end
    ):
        end_text = window.end.isoformat() if window.end else "unknown date"
        return AvailabilityResult(
            status=AvailabilityStatus.CLOSED,
            is_available=False,
            expired=True,
            cycle=window.cycle,
            start=window.start,
            end=window.end,
            as_of=as_of,
            reason=f"Application window closed (ended {end_text}); availability is closed without changing qualification.",
            evidence_ids=window_ev_ids,
        )

    if window.status is WindowStatus.UPCOMING or (
        window.start is not None and as_of is not None and as_of < window.start
    ):
        start_text = window.start.isoformat() if window.start else "a future date"
        return AvailabilityResult(
            status=AvailabilityStatus.UPCOMING,
            is_available=False,
            expired=False,
            cycle=window.cycle,
            start=window.start,
            end=window.end,
            as_of=as_of,
            reason=f"Application window is upcoming (opens {start_text}).",
            evidence_ids=window_ev_ids,
        )

    if window.status is WindowStatus.ROLLING:
        return AvailabilityResult(
            status=AvailabilityStatus.ROLLING,
            is_available=True,
            expired=False,
            cycle=window.cycle,
            start=window.start,
            end=window.end,
            as_of=as_of,
            reason="Application window is rolling.",
            evidence_ids=window_ev_ids,
        )

    if window.status is WindowStatus.OPEN:
        return AvailabilityResult(
            status=AvailabilityStatus.OPEN,
            is_available=True,
            expired=False,
            cycle=window.cycle,
            start=window.start,
            end=window.end,
            as_of=as_of,
            reason="Application window is open.",
            evidence_ids=window_ev_ids,
        )

    return AvailabilityResult(
        status=AvailabilityStatus.UNKNOWN,
        is_available=None,
        expired=False,
        cycle=window.cycle,
        start=window.start,
        end=window.end,
        as_of=as_of,
        reason="Application window status is unknown.",
        evidence_ids=window_ev_ids,
    )


def evaluate_residence(
    scheme: SchemeRecord,
    answers: Mapping[str, AnswerInput],
    conditions: Sequence[ConditionResult],
) -> ResidenceResult:
    """Summarize domicile/residence evaluation separately from other criteria."""
    residence_conditions = [c for c in conditions if c.field in RESIDENCE_FIELDS]

    observed_residence: str | None = None
    for field_name in ("domicile", "permanent_residence", "state", "residence", "residence_state", "district", "ut"):
        if field_name in answers:
            ans = _coerce_answer(answers[field_name])
            if ans.confirmed and isinstance(ans.value, str) and ans.value.strip():
                observed_residence = ans.value
                break

    if residence_conditions:
        if any(c.status is ConditionStatus.FAIL for c in residence_conditions):
            failed = next(c for c in residence_conditions if c.status is ConditionStatus.FAIL)
            return ResidenceResult(
                status=ConditionStatus.FAIL,
                scheme_jurisdictions=scheme.jurisdictions,
                observed_residence=observed_residence,
                reason=failed.reason,
                missing_field=None,
            )
        if any(c.status is ConditionStatus.UNKNOWN for c in residence_conditions):
            unk = next(c for c in residence_conditions if c.status is ConditionStatus.UNKNOWN)
            return ResidenceResult(
                status=ConditionStatus.UNKNOWN,
                scheme_jurisdictions=scheme.jurisdictions,
                observed_residence=observed_residence,
                reason=unk.reason,
                missing_field=unk.missing_field,
            )
        return ResidenceResult(
            status=ConditionStatus.PASS,
            scheme_jurisdictions=scheme.jurisdictions,
            observed_residence=observed_residence,
            reason="Confirmed residence satisfies scheme rules.",
            missing_field=None,
        )

    if any(j in ALL_INDIA_MARKERS for j in scheme.jurisdictions):
        return ResidenceResult(
            status=ConditionStatus.PASS,
            scheme_jurisdictions=scheme.jurisdictions,
            observed_residence=observed_residence,
            reason="Nationwide jurisdiction applies.",
            missing_field=None,
        )

    if observed_residence is None:
        return ResidenceResult(
            status=ConditionStatus.UNKNOWN,
            scheme_jurisdictions=scheme.jurisdictions,
            observed_residence=None,
            reason=f"Applicant residence/domicile is unknown for jurisdictions {list(scheme.jurisdictions)}.",
            missing_field="state",
        )

    if observed_residence in scheme.jurisdictions:
        return ResidenceResult(
            status=ConditionStatus.PASS,
            scheme_jurisdictions=scheme.jurisdictions,
            observed_residence=observed_residence,
            reason=f"Residence {observed_residence!r} matches scheme jurisdictions.",
            missing_field=None,
        )

    return ResidenceResult(
        status=ConditionStatus.FAIL,
        scheme_jurisdictions=scheme.jurisdictions,
        observed_residence=observed_residence,
        reason=f"Residence {observed_residence!r} is outside scheme jurisdictions {list(scheme.jurisdictions)}.",
        missing_field=None,
    )


def evaluate_readiness(
    checklists: Sequence[ChecklistDocument],
    *,
    path: ChecklistPath = ChecklistPath.FRESH,
    documents_held: Collection[str] | Mapping[str, bool] | None = None,
    rule_results_by_id: Mapping[str, RuleEvaluation] | None = None,
    extra_trigger_rules: Mapping[str, EligibilityRule | RuleSpec] | None = None,
    answers: Mapping[str, AnswerInput] | None = None,
    evidence_map: Mapping[str, EvidenceItem] | None = None,
    source_map: Mapping[str, SourceEntry] | None = None,
    as_of: date | None = None,
) -> ReadinessResult:
    """Evaluate document/certificate readiness, including alternative proof groups."""
    path_docs = [doc for doc in checklists if doc.path is path]

    held_lookup: dict[str, bool] | None = None
    if documents_held is not None:
        if isinstance(documents_held, Mapping):
            held_lookup = {str(k): bool(v) for k, v in documents_held.items()}
        else:
            held_lookup = {str(doc_id): True for doc_id in documents_held}

    rule_cache = dict(rule_results_by_id or {})

    def _trigger_applicable(trigger_rule_id: str | None) -> bool | None:
        if trigger_rule_id is None:
            return True
        rule_eval = rule_cache.get(trigger_rule_id)
        if rule_eval is None and extra_trigger_rules and trigger_rule_id in extra_trigger_rules:
            rule_eval = evaluate_rule(
                extra_trigger_rules[trigger_rule_id],
                answers or {},
                evidence_map=evidence_map,
                source_map=source_map,
                as_of=as_of,
            )
            rule_cache[trigger_rule_id] = rule_eval
        if rule_eval is None:
            return None
        if rule_eval.status is ConditionStatus.PASS:
            return True
        if rule_eval.status is ConditionStatus.FAIL:
            return False
        return None

    doc_results: list[DocumentCheckResult] = []
    group_members: dict[str, list[DocumentCheckResult]] = {}
    missing_doc_ids: list[str] = []

    for doc in path_docs:
        applicable = _trigger_applicable(doc.trigger_rule_id)
        if held_lookup is None:
            satisfied: bool | None = None
        else:
            satisfied = bool(held_lookup.get(doc.id, False))

        _, official_refs, _ = _build_evidence_context(
            doc.evidence_ids, evidence_map, source_map or {}
        )
        doc_res = DocumentCheckResult(
            document_id=doc.id,
            label=doc.label,
            path=doc.path,
            requirement=doc.requirement,
            trigger_rule_id=doc.trigger_rule_id,
            alternative_group=doc.alternative_group,
            applicable=applicable,
            satisfied=satisfied,
            evidence_ids=doc.evidence_ids,
            official_references=official_refs,
        )
        doc_results.append(doc_res)

        if doc.alternative_group is not None:
            group_members.setdefault(doc.alternative_group, []).append(doc_res)
        elif applicable is True and doc.requirement != "optional" and satisfied is False:
            missing_doc_ids.append(doc.id)

    alt_group_results: list[AlternativeGroupResult] = []
    missing_alt_groups: list[str] = []
    for group_id, members in group_members.items():
        applicable_states = [m.applicable for m in members]
        if any(state is True for state in applicable_states):
            grp_applicable: bool | None = True
        elif all(state is False for state in applicable_states):
            grp_applicable = False
        else:
            grp_applicable = None

        applicable_members = [m for m in members if m.applicable is not False]
        if grp_applicable is False:
            grp_satisfied: bool | None = True
            satisfied_by: tuple[str, ...] = ()
            grp_reason = f"Alternative proof group {group_id!r} is not triggered."
        elif held_lookup is None:
            grp_satisfied = None
            satisfied_by = ()
            grp_reason = (
                f"Any one document in {group_id!r} ({[m.document_id for m in applicable_members]}) satisfies this requirement."
            )
        else:
            matched_ids = tuple(
                m.document_id for m in applicable_members if m.satisfied is True
            )
            grp_satisfied = len(matched_ids) > 0
            satisfied_by = matched_ids
            if grp_satisfied:
                grp_reason = (
                    f"Alternative proof group {group_id!r} satisfied by {', '.join(matched_ids)}."
                )
            else:
                grp_reason = (
                    f"Missing all documents in alternative proof group {group_id!r}; provide one of {[m.document_id for m in applicable_members]}."
                )
                if grp_applicable is True:
                    missing_alt_groups.append(group_id)

        alt_group_results.append(
            AlternativeGroupResult(
                group_id=group_id,
                path=path,
                document_ids=tuple(m.document_id for m in members),
                applicable=grp_applicable,
                satisfied=grp_satisfied,
                satisfied_by=satisfied_by,
                evidence_ids=_dedupe_tuple(
                    eid for m in members for eid in m.evidence_ids
                ),
                reason=grp_reason,
            )
        )

    any_unknown_trigger = any(
        doc.applicable is None for doc in doc_results if doc.requirement != "optional"
    )
    if missing_doc_ids or missing_alt_groups:
        status = ReadinessStatus.MISSING_DOCUMENTS
        reason = "Required certificate(s) or alternative proof group(s) are missing; this affects readiness only, not eligibility."
    elif not path_docs:
        status = ReadinessStatus.READY
        reason = f"No documents listed for the {path.value} path."
    elif held_lookup is None or any_unknown_trigger:
        status = ReadinessStatus.UNKNOWN
        reason = "Document availability or conditional document applicability has not been confirmed."
    else:
        status = ReadinessStatus.READY
        reason = "All required documents and alternative proof groups are satisfied."

    return ReadinessResult(
        status=status,
        path=path,
        documents=tuple(doc_results),
        alternative_groups=tuple(alt_group_results),
        missing_document_ids=tuple(missing_doc_ids),
        missing_alternative_groups=tuple(missing_alt_groups),
        reason=reason,
    )


def discover_combination_restrictions(
    schemes: Sequence[SchemeRecord],
    *,
    evidence_map: Mapping[str, EvidenceItem] | None = None,
    known_scheme_ids: Collection[str] | None = None,
) -> tuple[CombinationRestriction, ...]:
    """Extract explicit non-stacking restrictions declared in scheme records/evidence."""
    known_ids = (
        set(known_scheme_ids)
        if known_scheme_ids is not None
        else ({scheme.id for scheme in schemes} if len(schemes) > 1 else None)
    )
    found: dict[tuple[str, str], CombinationRestriction] = {}

    for scheme in schemes:
        scheme_ev_ids = tuple(
            ev.id
            for ev in (evidence_map or {}).values()
            if ev.scheme_id == scheme.id and ev.field in {"eligibility", "benefits"}
        )
        texts: list[str] = list(scheme.issues)
        for benefit in scheme.benefits:
            if benefit.conditions:
                texts.append(benefit.conditions)
        for text in texts:
            for pattern in _NON_STACKING_PATTERNS:
                for match in pattern.finditer(text):
                    other_id = match.group(1).rstrip(".,;:")
                    if other_id == scheme.id:
                        continue
                    if known_ids is not None:
                        if other_id not in known_ids:
                            continue
                    elif "-" not in other_id:
                        continue
                    pair = (scheme.id, other_id)
                    if pair not in found:
                        found[pair] = CombinationRestriction(
                            scheme_id=scheme.id,
                            incompatible_with=other_id,
                            reason=text,
                            evidence_ids=scheme_ev_ids,
                            cycle=scheme.window.cycle if scheme.window else None,
                        )
    return tuple(found.values())


def evaluate_combination_restrictions(
    scheme: SchemeRecord,
    restrictions: Sequence[CombinationRestriction],
    active_or_selected_scheme_ids: Collection[str],
) -> tuple[tuple[CombinationRestrictionResult, ...], bool]:
    """Evaluate non-stacking restrictions for a scheme against active/selected schemes."""
    active_set = set(active_or_selected_scheme_ids)
    results: list[CombinationRestrictionResult] = []
    seen_pairs: set[tuple[str, str]] = set()

    for restriction in restrictions:
        if restriction.scheme_id == scheme.id:
            other_id = restriction.incompatible_with
        elif restriction.incompatible_with == scheme.id:
            other_id = restriction.scheme_id
        else:
            continue

        pair = (scheme.id, other_id)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)

        conflict = other_id in active_set
        results.append(
            CombinationRestrictionResult(
                scheme_id=scheme.id,
                incompatible_with=other_id,
                conflict_detected=conflict,
                reason=restriction.reason,
                evidence_ids=restriction.evidence_ids,
                cycle=restriction.cycle,
            )
        )

    has_conflict = any(res.conflict_detected for res in results)
    return tuple(results), has_conflict


def _index_evidence(
    evidence: Sequence[EvidenceItem] | Mapping[str, EvidenceItem] | None,
) -> Mapping[str, EvidenceItem] | None:
    if evidence is None:
        return None
    if isinstance(evidence, Mapping):
        return evidence
    return {item.id: item for item in evidence}


def _index_sources(
    sources: Sequence[SourceEntry] | Mapping[str, SourceEntry] | None,
) -> Mapping[str, SourceEntry]:
    if sources is None:
        return {}
    if isinstance(sources, Mapping):
        return sources
    return {item.id: item for item in sources}


def evaluate_scheme(
    scheme: SchemeRecord,
    rules: Sequence[EligibilityRule | RuleSpec | Mapping[str, Any]],
    answers: Mapping[str, AnswerInput],
    *,
    checklists: Sequence[ChecklistDocument] = (),
    documents_held: Collection[str] | Mapping[str, bool] | None = None,
    checklist_path: ChecklistPath = ChecklistPath.FRESH,
    evidence: Sequence[EvidenceItem] | Mapping[str, EvidenceItem] | None = None,
    sources: Sequence[SourceEntry] | Mapping[str, SourceEntry] | None = None,
    combination_restrictions: Sequence[CombinationRestriction] = (),
    active_or_selected_scheme_ids: Collection[str] = (),
    as_of: date | None = None,
) -> SchemeEvaluationResult:
    """Evaluate one scheme against confirmed answers without guessing.

    Returns a complete immutable SchemeEvaluationResult keeping rule IDs,
    fields, reasons, evidence IDs, official references, missing fields,
    and separate assessments for intake window availability, residence,
    document readiness, and combination restrictions.
    """
    evidence_map = _index_evidence(evidence)
    source_map = _index_sources(sources)

    rule_results = tuple(
        evaluate_rule(
            rule,
            answers,
            evidence_map=evidence_map,
            source_map=source_map,
            as_of=as_of,
        )
        for rule in rules
    )

    all_conditions = tuple(
        cond for rule_res in rule_results for cond in rule_res.conditions
    )
    unresolved_conditions = tuple(
        cond for rule_res in rule_results for cond in rule_res.unresolved_conditions
    )

    passed_count = sum(1 for c in all_conditions if c.status is ConditionStatus.PASS)
    failed_count = sum(1 for c in all_conditions if c.status is ConditionStatus.FAIL)
    unknown_count = sum(1 for c in all_conditions if c.status is ConditionStatus.UNKNOWN)
    counts = EvaluationCounts(
        passed=passed_count,
        failed=failed_count,
        unknown=unknown_count,
        total=len(all_conditions),
    )

    missing_fields = _dedupe_tuple(
        f for rule_res in rule_results for f in rule_res.missing_fields
    )
    missing_question_ids = _dedupe_tuple(
        q for rule_res in rule_results for q in rule_res.missing_question_ids
    )
    evidence_ids = _dedupe_tuple(
        eid for rule_res in rule_results for eid in rule_res.evidence_ids
    )
    missing_evidence_ids = _dedupe_tuple(
        eid for rule_res in rule_results for eid in rule_res.missing_evidence_ids
    )

    ev_by_id: dict[str, EvidenceReference] = {}
    ref_by_id: dict[str, OfficialReference] = {}
    for rule_res in rule_results:
        for ev in rule_res.evidence:
            ev_by_id.setdefault(ev.evidence_id, ev)
        for ref in rule_res.official_references:
            ref_by_id.setdefault(ref.evidence_id, ref)

    review_reasons_list: list[str] = []
    if not rule_results:
        review_reasons_list.append("no_rules")
    for rule_res in rule_results:
        review_reasons_list.extend(rule_res.review_reasons)

    unrecognized_units = _dedupe_tuple(
        cond.unit
        for cond in all_conditions
        if cond.reason_code is ConditionReasonCode.UNRECOGNIZED_UNIT
        and cond.unit is not None
    )
    unhandled_exceptions = _dedupe_tuple(
        exc
        for cond in all_conditions
        if cond.reason_code is ConditionReasonCode.UNHANDLED_EXCEPTION
        for exc in cond.exceptions
    )

    review_reasons = _dedupe_tuple(review_reasons_list)
    manual_review_required = bool(
        not rule_results
        or any(rule_res.manual_review_required for rule_res in rule_results)
    )

    rule_statuses = [rule_res.status for rule_res in rule_results]
    if not rule_results:
        eligibility_status = ConditionStatus.UNKNOWN
        decision = DecisionLabel.OFFICIAL_REVIEW_NEEDED
        reason = "No machine-evaluable eligibility rules are available; official review needed."
    elif ConditionStatus.FAIL in rule_statuses:
        eligibility_status = ConditionStatus.FAIL
        decision = DecisionLabel.CRITERION_NOT_MET
        reason = "One or more required eligibility criteria were not met."
    elif manual_review_required:
        eligibility_status = ConditionStatus.UNKNOWN
        decision = DecisionLabel.OFFICIAL_REVIEW_NEEDED
        reason = "Unresolved rule operators, exceptions, missing evidence, or ambiguous units/periods require official review."
    elif ConditionStatus.UNKNOWN in rule_statuses:
        eligibility_status = ConditionStatus.UNKNOWN
        decision = DecisionLabel.MORE_INFO_NEEDED
        reason = "More confirmed information is needed before eligibility can be assessed."
    else:
        eligibility_status = ConditionStatus.PASS
        decision = DecisionLabel.POTENTIAL_MATCH
        reason = "Confirmed answers match the evaluated criteria; official verification is still required."

    availability = evaluate_availability(
        scheme, as_of=as_of, evidence_map=evidence_map
    )
    residence = evaluate_residence(scheme, answers, all_conditions)
    rule_results_by_id = {rule_res.rule_id: rule_res for rule_res in rule_results}
    readiness = evaluate_readiness(
        checklists,
        path=checklist_path,
        documents_held=documents_held,
        rule_results_by_id=rule_results_by_id,
        answers=answers,
        evidence_map=evidence_map,
        source_map=source_map,
        as_of=as_of,
    )

    effective_restrictions = (
        combination_restrictions
        if combination_restrictions
        else discover_combination_restrictions([scheme], evidence_map=evidence_map)
    )
    restriction_results, has_combination_conflict = evaluate_combination_restrictions(
        scheme, effective_restrictions, active_or_selected_scheme_ids
    )

    return SchemeEvaluationResult(
        scheme_id=scheme.id,
        scheme_name=scheme.name,
        decision=decision,
        eligibility_status=eligibility_status,
        reason=reason,
        rule_results=rule_results,
        conditions=all_conditions,
        unresolved_conditions=unresolved_conditions,
        counts=counts,
        missing_fields=missing_fields,
        missing_question_ids=missing_question_ids,
        evidence_ids=evidence_ids,
        missing_evidence_ids=missing_evidence_ids,
        evidence=tuple(ev_by_id.values()),
        official_references=tuple(ref_by_id.values()),
        availability=availability,
        residence=residence,
        readiness=readiness,
        combination_restrictions=restriction_results,
        has_combination_conflict=has_combination_conflict,
        manual_review_required=manual_review_required,
        review_reasons=review_reasons,
        unrecognized_units=unrecognized_units,
        unhandled_exceptions=unhandled_exceptions,
        as_of=as_of,
    )


def evaluate_resolved_scheme(
    detail: ResolvedSchemeDetail,
    answers: Mapping[str, AnswerInput],
    *,
    documents_held: Collection[str] | Mapping[str, bool] | None = None,
    checklist_path: ChecklistPath = ChecklistPath.FRESH,
    combination_restrictions: Sequence[CombinationRestriction] = (),
    active_or_selected_scheme_ids: Collection[str] = (),
    as_of: date | None = None,
) -> SchemeEvaluationResult:
    """Convenience wrapper evaluating a ResolvedSchemeDetail from the Catalogue."""
    return evaluate_scheme(
        detail.scheme,
        detail.rules,
        answers,
        checklists=tuple(item.document for item in detail.checklists),
        documents_held=documents_held,
        checklist_path=checklist_path,
        evidence=detail.evidence,
        sources=detail.sources,
        combination_restrictions=combination_restrictions,
        active_or_selected_scheme_ids=active_or_selected_scheme_ids,
        as_of=as_of,
    )


def evaluate_scheme_bundle(
    schemes: Sequence[SchemeRecord],
    rules_by_scheme: Mapping[str, Sequence[EligibilityRule | RuleSpec | Mapping[str, Any]]],
    answers: Mapping[str, AnswerInput],
    *,
    checklists_by_scheme: Mapping[str, Sequence[ChecklistDocument]] | None = None,
    documents_held: Collection[str] | Mapping[str, bool] | None = None,
    checklist_path: ChecklistPath = ChecklistPath.FRESH,
    evidence: Sequence[EvidenceItem] | Mapping[str, EvidenceItem] | None = None,
    sources: Sequence[SourceEntry] | Mapping[str, SourceEntry] | None = None,
    combination_restrictions: Sequence[CombinationRestriction] = (),
    active_or_selected_scheme_ids: Collection[str] = (),
    as_of: date | None = None,
) -> SchemeBundleEvaluationResult:
    """Evaluate multiple schemes and detect overlapping non-stacking conflicts."""
    evidence_map = _index_evidence(evidence)
    discovered = discover_combination_restrictions(schemes, evidence_map=evidence_map)
    all_restrictions = tuple(combination_restrictions) + tuple(
        r
        for r in discovered
        if (r.scheme_id, r.incompatible_with)
        not in {(x.scheme_id, x.incompatible_with) for x in combination_restrictions}
    )

    preliminary: dict[str, SchemeEvaluationResult] = {}
    for scheme in schemes:
        preliminary[scheme.id] = evaluate_scheme(
            scheme,
            rules_by_scheme.get(scheme.id, ()),
            answers,
            checklists=(checklists_by_scheme or {}).get(scheme.id, ()),
            documents_held=documents_held,
            checklist_path=checklist_path,
            evidence=evidence_map,
            sources=sources,
            combination_restrictions=all_restrictions,
            active_or_selected_scheme_ids=active_or_selected_scheme_ids,
            as_of=as_of,
        )

    potentially_matched_ids = {
        sid
        for sid, res in preliminary.items()
        if res.decision is DecisionLabel.POTENTIAL_MATCH
    }

    final_results: dict[str, SchemeEvaluationResult] = {}
    all_conflicts: list[CombinationRestrictionResult] = []
    seen_conflict_pairs: set[tuple[str, str]] = set()

    for scheme in schemes:
        compare_ids = set(active_or_selected_scheme_ids) | (
            potentially_matched_ids - {scheme.id}
        )
        res = evaluate_scheme(
            scheme,
            rules_by_scheme.get(scheme.id, ()),
            answers,
            checklists=(checklists_by_scheme or {}).get(scheme.id, ()),
            documents_held=documents_held,
            checklist_path=checklist_path,
            evidence=evidence_map,
            sources=sources,
            combination_restrictions=all_restrictions,
            active_or_selected_scheme_ids=compare_ids,
            as_of=as_of,
        )
        final_results[scheme.id] = res
        for restriction_res in res.combination_restrictions:
            if restriction_res.conflict_detected:
                pair = tuple(sorted((restriction_res.scheme_id, restriction_res.incompatible_with)))
                if pair not in seen_conflict_pairs:
                    seen_conflict_pairs.add(pair)
                    all_conflicts.append(restriction_res)

    passed = sum(res.counts.passed for res in final_results.values())
    failed = sum(res.counts.failed for res in final_results.values())
    unknown = sum(res.counts.unknown for res in final_results.values())
    return SchemeBundleEvaluationResult(
        scheme_results=final_results,
        combination_conflicts=tuple(all_conflicts),
        counts=EvaluationCounts(
            passed=passed,
            failed=failed,
            unknown=unknown,
            total=passed + failed + unknown,
        ),
    )

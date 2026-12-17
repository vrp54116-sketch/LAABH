"""Normalized input and output types for pure LAABH eligibility evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Any, Mapping, Union

from app.catalogue.models import (
    ChecklistPath,
    ComparisonOp,
    LogicalOp,
    PredicateValue,
    ScalarValue,
)


class ConditionStatus(str, Enum):
    """Kleene three-valued truth outcome for conditions and rule groups."""

    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class DecisionLabel(str, Enum):
    """Non-promissory eligibility decision labels exposed to results views."""

    POTENTIAL_MATCH = "Potential match"
    MORE_INFO_NEEDED = "More information needed"
    CRITERION_NOT_MET = "Criterion not met"
    OFFICIAL_REVIEW_NEEDED = "Official review needed"


class AvailabilityStatus(str, Enum):
    """Application intake window availability state, separate from eligibility."""

    OPEN = "open"
    ROLLING = "rolling"
    CLOSED = "closed"
    UPCOMING = "upcoming"
    UNKNOWN = "unknown"


class ReadinessStatus(str, Enum):
    """Document readiness state, separate from eligibility."""

    READY = "ready"
    MISSING_DOCUMENTS = "missing_documents"
    UNKNOWN = "unknown"


class ConditionReasonCode(str, Enum):
    """Machine-readable classification of why a condition or group resolved as it did."""

    MATCHED = "matched"
    NOT_MATCHED = "not_matched"
    MISSING_ANSWER = "missing_answer"
    UNCONFIRMED_ANSWER = "unconfirmed_answer"
    UNKNOWN_RESIDENCE = "unknown_residence"
    UNRECOGNIZED_UNIT = "unrecognized_unit"
    UNIT_MISMATCH = "unit_mismatch"
    MISSING_PERIOD = "missing_period"
    UNRECOGNIZED_PERIOD = "unrecognized_period"
    PERIOD_MISMATCH = "period_mismatch"
    SUBJECT_MISMATCH = "subject_mismatch"
    UNSUPPORTED_OPERATOR = "unsupported_operator"
    UNHANDLED_EXCEPTION = "unhandled_exception"
    TYPE_MISMATCH = "type_mismatch"
    OUTSIDE_DATE_CONTEXT = "outside_date_context"
    EMPTY_GROUP = "empty_group"
    GROUP_RESOLVED = "group_resolved"
    GROUP_UNRESOLVED = "group_unresolved"


DEFAULT_GUARANTEE_DISCLAIMER = (
    "This assessment is guidance only and does not guarantee approval or benefit "
    "disbursement; official verification by the administering authority is required."
)


@dataclass(frozen=True)
class FactAnswer:
    """Confirmed (or explicitly unconfirmed) answer carrying optional unit/period/subject context."""

    value: ScalarValue
    confirmed: bool = True
    unit: str | None = None
    period: str | None = None
    subject: str | None = None
    as_of: date | None = None
    integer_interval: tuple[int | float, int | float] | None = None


AnswerInput = Union[FactAnswer, ScalarValue]


@dataclass(frozen=True)
class DateContext:
    """Pure date boundary context for evaluating time-sensitive rules and windows."""

    as_of: date | None = None
    effective_from: date | None = None
    effective_to: date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat() if self.as_of else None,
            "effective_from": self.effective_from.isoformat() if self.effective_from else None,
            "effective_to": self.effective_to.isoformat() if self.effective_to else None,
        }


@dataclass(frozen=True)
class RuleException:
    """Exception clause attached to a rule or predicate."""

    description: str
    id: str | None = None
    condition: Any | None = None
    effect: str = "manual_review"


@dataclass(frozen=True)
class PredicateSpec:
    """Extended leaf predicate supporting unsupported ops, subject, exceptions, and dates."""

    field: str
    op: ComparisonOp | str
    value: PredicateValue | Any
    unit: str | None = None
    period: str | None = None
    question_id: str | None = None
    subject: str | None = None
    exceptions: tuple[RuleException | str, ...] = ()
    date_context: DateContext | None = None


@dataclass(frozen=True)
class GroupSpec:
    """Extended composite group supporting unsupported ops and exceptions."""

    op: LogicalOp | str
    children: tuple[Any, ...]
    exceptions: tuple[RuleException | str, ...] = ()


@dataclass(frozen=True)
class RuleSpec:
    """Extended rule specification accepted alongside normalized EligibilityRule."""

    id: str
    scheme_id: str
    expression: Any
    evidence_ids: tuple[str, ...] = ()
    subject: str | None = None
    exceptions: tuple[RuleException | str, ...] = ()
    date_context: DateContext | None = None


@dataclass(frozen=True)
class CombinationRestriction:
    """Non-stacking / overlapping benefit restriction between two schemes."""

    scheme_id: str
    incompatible_with: str
    reason: str
    evidence_ids: tuple[str, ...] = ()
    cycle: str | None = None


@dataclass(frozen=True)
class OfficialReference:
    """Linkable provenance reference to an official source and locator."""

    evidence_id: str
    source_id: str
    url: str | None
    locator: str
    fact: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "source_id": self.source_id,
            "url": self.url,
            "locator": self.locator,
            "fact": self.fact,
        }


@dataclass(frozen=True)
class EvidenceReference:
    """Evidence item enriched with resolved source URL when available."""

    evidence_id: str
    scheme_id: str
    source_id: str
    field: str
    locator: str
    fact: str
    url: str | None = None

    def to_official_reference(self) -> OfficialReference:
        return OfficialReference(
            evidence_id=self.evidence_id,
            source_id=self.source_id,
            url=self.url,
            locator=self.locator,
            fact=self.fact,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "scheme_id": self.scheme_id,
            "source_id": self.source_id,
            "field": self.field,
            "locator": self.locator,
            "fact": self.fact,
            "url": self.url,
        }


@dataclass(frozen=True)
class ConditionResult:
    """Per-condition evaluation outcome with provenance and context."""

    rule_id: str
    field: str
    op: str
    expected_value: Any
    observed_value: Any
    status: ConditionStatus
    reason: str
    reason_code: ConditionReasonCode
    evidence_ids: tuple[str, ...]
    missing_field: str | None = None
    question_id: str | None = None
    subject: str | None = None
    unit: str | None = None
    period: str | None = None
    exceptions: tuple[str, ...] = ()
    date_context: DateContext | None = None
    manual_review_required: bool = False
    evidence: tuple[EvidenceReference, ...] = ()
    official_references: tuple[OfficialReference, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "field": self.field,
            "op": self.op,
            "expected_value": self.expected_value,
            "observed_value": self.observed_value,
            "status": self.status.value,
            "reason": self.reason,
            "reason_code": self.reason_code.value,
            "evidence_ids": list(self.evidence_ids),
            "missing_field": self.missing_field,
            "question_id": self.question_id,
            "subject": self.subject,
            "unit": self.unit,
            "period": self.period,
            "exceptions": list(self.exceptions),
            "date_context": self.date_context.to_dict() if self.date_context else None,
            "manual_review_required": self.manual_review_required,
            "evidence": [item.to_dict() for item in self.evidence],
            "official_references": [ref.to_dict() for ref in self.official_references],
        }


@dataclass(frozen=True)
class ExpressionNodeResult:
    """Evaluation result node mirroring nested all/any/none expression trees."""

    node_type: str
    op: str
    status: ConditionStatus
    reason: str
    reason_code: ConditionReasonCode
    manual_review_required: bool = False
    children: tuple[ExpressionNodeResult, ...] = ()
    condition: ConditionResult | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_type": self.node_type,
            "op": self.op,
            "status": self.status.value,
            "reason": self.reason,
            "reason_code": self.reason_code.value,
            "manual_review_required": self.manual_review_required,
            "children": [child.to_dict() for child in self.children],
            "condition": self.condition.to_dict() if self.condition else None,
        }


@dataclass(frozen=True)
class EvaluationCounts:
    """Condition-level pass, failure, and unknown counts."""

    passed: int
    failed: int
    unknown: int
    total: int

    def to_dict(self) -> dict[str, int]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "unknown": self.unknown,
            "total": self.total,
        }


@dataclass(frozen=True)
class RuleEvaluation:
    """Evaluation outcome for a single rule."""

    rule_id: str
    scheme_id: str
    status: ConditionStatus
    decision: DecisionLabel
    reason: str
    evidence_ids: tuple[str, ...]
    missing_evidence_ids: tuple[str, ...]
    evidence: tuple[EvidenceReference, ...]
    official_references: tuple[OfficialReference, ...]
    missing_fields: tuple[str, ...]
    missing_question_ids: tuple[str, ...]
    manual_review_required: bool
    review_reasons: tuple[str, ...]
    expression_result: ExpressionNodeResult
    conditions: tuple[ConditionResult, ...]
    unresolved_conditions: tuple[ConditionResult, ...]
    subject: str | None = None
    exceptions: tuple[str, ...] = ()
    date_context: DateContext | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "scheme_id": self.scheme_id,
            "status": self.status.value,
            "decision": self.decision.value,
            "reason": self.reason,
            "evidence_ids": list(self.evidence_ids),
            "missing_evidence_ids": list(self.missing_evidence_ids),
            "evidence": [item.to_dict() for item in self.evidence],
            "official_references": [ref.to_dict() for ref in self.official_references],
            "missing_fields": list(self.missing_fields),
            "missing_question_ids": list(self.missing_question_ids),
            "manual_review_required": self.manual_review_required,
            "review_reasons": list(self.review_reasons),
            "expression_result": self.expression_result.to_dict(),
            "conditions": [cond.to_dict() for cond in self.conditions],
            "unresolved_conditions": [cond.to_dict() for cond in self.unresolved_conditions],
            "subject": self.subject,
            "exceptions": list(self.exceptions),
            "date_context": self.date_context.to_dict() if self.date_context else None,
        }


@dataclass(frozen=True)
class AvailabilityResult:
    """Application intake window availability, evaluated separately from qualification."""

    status: AvailabilityStatus
    is_available: bool | None
    expired: bool
    cycle: str | None
    start: date | None
    end: date | None
    as_of: date | None
    reason: str
    evidence_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "is_available": self.is_available,
            "expired": self.expired,
            "cycle": self.cycle,
            "start": self.start.isoformat() if self.start else None,
            "end": self.end.isoformat() if self.end else None,
            "as_of": self.as_of.isoformat() if self.as_of else None,
            "reason": self.reason,
            "evidence_ids": list(self.evidence_ids),
        }


@dataclass(frozen=True)
class ResidenceResult:
    """Separate tracking for domicile/residence certainty and jurisdiction match."""

    status: ConditionStatus
    scheme_jurisdictions: tuple[str, ...]
    observed_residence: str | None
    reason: str
    missing_field: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "scheme_jurisdictions": list(self.scheme_jurisdictions),
            "observed_residence": self.observed_residence,
            "reason": self.reason,
            "missing_field": self.missing_field,
        }


@dataclass(frozen=True)
class DocumentCheckResult:
    """Readiness evaluation for an individual checklist document."""

    document_id: str
    label: str | None
    path: ChecklistPath
    requirement: str | None
    trigger_rule_id: str | None
    alternative_group: str | None
    applicable: bool | None
    satisfied: bool | None
    evidence_ids: tuple[str, ...]
    official_references: tuple[OfficialReference, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "label": self.label,
            "path": self.path.value,
            "requirement": self.requirement,
            "trigger_rule_id": self.trigger_rule_id,
            "alternative_group": self.alternative_group,
            "applicable": self.applicable,
            "satisfied": self.satisfied,
            "evidence_ids": list(self.evidence_ids),
            "official_references": [ref.to_dict() for ref in self.official_references],
        }


@dataclass(frozen=True)
class AlternativeGroupResult:
    """Readiness evaluation for a group of alternative proof documents (any one satisfies)."""

    group_id: str
    path: ChecklistPath
    document_ids: tuple[str, ...]
    applicable: bool | None
    satisfied: bool | None
    satisfied_by: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_id": self.group_id,
            "path": self.path.value,
            "document_ids": list(self.document_ids),
            "applicable": self.applicable,
            "satisfied": self.satisfied,
            "satisfied_by": list(self.satisfied_by),
            "evidence_ids": list(self.evidence_ids),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ReadinessResult:
    """Document readiness outcome, kept strictly separate from eligibility."""

    status: ReadinessStatus
    path: ChecklistPath
    documents: tuple[DocumentCheckResult, ...]
    alternative_groups: tuple[AlternativeGroupResult, ...]
    missing_document_ids: tuple[str, ...]
    missing_alternative_groups: tuple[str, ...]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "path": self.path.value,
            "documents": [doc.to_dict() for doc in self.documents],
            "alternative_groups": [grp.to_dict() for grp in self.alternative_groups],
            "missing_document_ids": list(self.missing_document_ids),
            "missing_alternative_groups": list(self.missing_alternative_groups),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class CombinationRestrictionResult:
    """Evaluated non-stacking rule against active or simultaneously matched schemes."""

    scheme_id: str
    incompatible_with: str
    conflict_detected: bool
    reason: str
    evidence_ids: tuple[str, ...] = ()
    cycle: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "scheme_id": self.scheme_id,
            "incompatible_with": self.incompatible_with,
            "conflict_detected": self.conflict_detected,
            "reason": self.reason,
            "evidence_ids": list(self.evidence_ids),
            "cycle": self.cycle,
        }


@dataclass(frozen=True)
class ResultsViewCondition:
    """Results-view projection for a single evaluated condition."""

    rule_id: str
    field: str
    status: ConditionStatus
    decision: DecisionLabel
    reason: str
    missing_field: str | None
    evidence_ids: tuple[str, ...]
    official_references: tuple[OfficialReference, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "field": self.field,
            "status": self.status.value,
            "decision": self.decision.value,
            "reason": self.reason,
            "missing_field": self.missing_field,
            "evidence_ids": list(self.evidence_ids),
            "official_references": [ref.to_dict() for ref in self.official_references],
        }


@dataclass(frozen=True)
class ResultsViewRule:
    """Results-view projection for a rule with stable rule_id, field(s), decision, evidence_ids."""

    rule_id: str
    field: str | None
    fields: tuple[str, ...]
    status: ConditionStatus
    decision: DecisionLabel
    reason: str
    missing_fields: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    official_references: tuple[OfficialReference, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "field": self.field,
            "fields": list(self.fields),
            "status": self.status.value,
            "decision": self.decision.value,
            "reason": self.reason,
            "missing_fields": list(self.missing_fields),
            "evidence_ids": list(self.evidence_ids),
            "official_references": [ref.to_dict() for ref in self.official_references],
        }


@dataclass(frozen=True)
class ResultsViewPayload:
    """Structured payload returned to the results view."""

    scheme_id: str
    scheme_name: str | None
    decision: DecisionLabel
    availability: AvailabilityResult
    readiness: ReadinessResult
    counts: EvaluationCounts
    evidence_ids: tuple[str, ...]
    official_references: tuple[OfficialReference, ...]
    rule_items: tuple[ResultsViewRule, ...]
    condition_items: tuple[ResultsViewCondition, ...]
    combination_restrictions: tuple[CombinationRestrictionResult, ...]
    has_combination_conflict: bool
    manual_review_required: bool
    review_reasons: tuple[str, ...]
    guarantee_disclaimer: str = DEFAULT_GUARANTEE_DISCLAIMER

    def to_dict(self) -> dict[str, Any]:
        return {
            "scheme_id": self.scheme_id,
            "scheme_name": self.scheme_name,
            "decision": self.decision.value,
            "availability": self.availability.to_dict(),
            "readiness": self.readiness.to_dict(),
            "counts": self.counts.to_dict(),
            "evidence_ids": list(self.evidence_ids),
            "official_references": [ref.to_dict() for ref in self.official_references],
            "rule_items": [item.to_dict() for item in self.rule_items],
            "condition_items": [item.to_dict() for item in self.condition_items],
            "combination_restrictions": [
                item.to_dict() for item in self.combination_restrictions
            ],
            "has_combination_conflict": self.has_combination_conflict,
            "manual_review_required": self.manual_review_required,
            "review_reasons": list(self.review_reasons),
            "guarantee_disclaimer": self.guarantee_disclaimer,
        }


@dataclass(frozen=True)
class SchemeEvaluationResult:
    """Complete pure evaluation result for a single scheme."""

    scheme_id: str
    scheme_name: str | None
    decision: DecisionLabel
    eligibility_status: ConditionStatus
    reason: str
    rule_results: tuple[RuleEvaluation, ...]
    conditions: tuple[ConditionResult, ...]
    unresolved_conditions: tuple[ConditionResult, ...]
    counts: EvaluationCounts
    missing_fields: tuple[str, ...]
    missing_question_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    missing_evidence_ids: tuple[str, ...]
    evidence: tuple[EvidenceReference, ...]
    official_references: tuple[OfficialReference, ...]
    availability: AvailabilityResult
    residence: ResidenceResult
    readiness: ReadinessResult
    combination_restrictions: tuple[CombinationRestrictionResult, ...]
    has_combination_conflict: bool
    manual_review_required: bool
    review_reasons: tuple[str, ...]
    unrecognized_units: tuple[str, ...]
    unhandled_exceptions: tuple[str, ...]
    as_of: date | None = None
    guarantee_disclaimer: str = DEFAULT_GUARANTEE_DISCLAIMER

    def to_results_view(self) -> ResultsViewPayload:
        """Project the evaluation into the results-view contract."""
        rule_items: list[ResultsViewRule] = []
        for rule_res in self.rule_results:
            fields = tuple(dict.fromkeys(c.field for c in rule_res.conditions))
            primary_field = fields[0] if len(fields) == 1 else None
            rule_items.append(
                ResultsViewRule(
                    rule_id=rule_res.rule_id,
                    field=primary_field,
                    fields=fields,
                    status=rule_res.status,
                    decision=rule_res.decision,
                    reason=rule_res.reason,
                    missing_fields=rule_res.missing_fields,
                    evidence_ids=rule_res.evidence_ids,
                    official_references=rule_res.official_references,
                )
            )

        condition_items = tuple(
            ResultsViewCondition(
                rule_id=cond.rule_id,
                field=cond.field,
                status=cond.status,
                decision=_condition_decision_label(cond),
                reason=cond.reason,
                missing_field=cond.missing_field,
                evidence_ids=cond.evidence_ids,
                official_references=cond.official_references,
            )
            for cond in self.conditions
        )

        return ResultsViewPayload(
            scheme_id=self.scheme_id,
            scheme_name=self.scheme_name,
            decision=self.decision,
            availability=self.availability,
            readiness=self.readiness,
            counts=self.counts,
            evidence_ids=self.evidence_ids,
            official_references=self.official_references,
            rule_items=tuple(rule_items),
            condition_items=condition_items,
            combination_restrictions=self.combination_restrictions,
            has_combination_conflict=self.has_combination_conflict,
            manual_review_required=self.manual_review_required,
            review_reasons=self.review_reasons,
            guarantee_disclaimer=self.guarantee_disclaimer,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "scheme_id": self.scheme_id,
            "scheme_name": self.scheme_name,
            "decision": self.decision.value,
            "eligibility_status": self.eligibility_status.value,
            "reason": self.reason,
            "rule_results": [item.to_dict() for item in self.rule_results],
            "conditions": [item.to_dict() for item in self.conditions],
            "unresolved_conditions": [item.to_dict() for item in self.unresolved_conditions],
            "counts": self.counts.to_dict(),
            "missing_fields": list(self.missing_fields),
            "missing_question_ids": list(self.missing_question_ids),
            "evidence_ids": list(self.evidence_ids),
            "missing_evidence_ids": list(self.missing_evidence_ids),
            "evidence": [item.to_dict() for item in self.evidence],
            "official_references": [ref.to_dict() for ref in self.official_references],
            "availability": self.availability.to_dict(),
            "residence": self.residence.to_dict(),
            "readiness": self.readiness.to_dict(),
            "combination_restrictions": [
                item.to_dict() for item in self.combination_restrictions
            ],
            "has_combination_conflict": self.has_combination_conflict,
            "manual_review_required": self.manual_review_required,
            "review_reasons": list(self.review_reasons),
            "unrecognized_units": list(self.unrecognized_units),
            "unhandled_exceptions": list(self.unhandled_exceptions),
            "as_of": self.as_of.isoformat() if self.as_of else None,
            "guarantee_disclaimer": self.guarantee_disclaimer,
        }


@dataclass(frozen=True)
class SchemeBundleEvaluationResult:
    """Multi-scheme evaluation result tracking pairwise non-stacking conflicts."""

    scheme_results: Mapping[str, SchemeEvaluationResult]
    combination_conflicts: tuple[CombinationRestrictionResult, ...]
    counts: EvaluationCounts
    guarantee_disclaimer: str = DEFAULT_GUARANTEE_DISCLAIMER


def _condition_decision_label(condition: ConditionResult) -> DecisionLabel:
    if condition.status is ConditionStatus.PASS:
        return DecisionLabel.POTENTIAL_MATCH
    if condition.status is ConditionStatus.FAIL:
        return DecisionLabel.CRITERION_NOT_MET
    if condition.manual_review_required:
        return DecisionLabel.OFFICIAL_REVIEW_NEEDED
    return DecisionLabel.MORE_INFO_NEEDED

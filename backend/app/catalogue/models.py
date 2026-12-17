"""Normalized internal catalogue types used by UI and search logic.

This module intentionally has zero knowledge of runtime file names or external
JSON, JSONL, and CSV field names.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Mapping, Union


class CatalogueMode(str, Enum):
    """Supported data source modes for the LAABH catalogue."""

    SAMPLE = "sample"
    REAL = "real"


class SchemeLevel(str, Enum):
    """Administrative tier of a benefit programme."""

    CENTRAL = "central"
    STATE = "state"
    UT = "ut"
    DISTRICT = "district"


class ReviewStatus(str, Enum):
    """Editorial verification status of a programme record."""

    VERIFIED = "verified"
    PENDING = "pending"
    SAMPLE = "sample"


class WindowStatus(str, Enum):
    """Application intake window state."""

    OPEN = "open"
    CLOSED = "closed"
    UPCOMING = "upcoming"
    ROLLING = "rolling"
    UNKNOWN = "unknown"


class ChecklistPath(str, Enum):
    """Application path to which a checklist document applies."""

    FRESH = "fresh"
    RENEWAL = "renewal"


class LogicalOp(str, Enum):
    """Boolean combinator for composite eligibility clauses."""

    ALL = "all"
    ANY = "any"
    NONE = "none"


class ComparisonOp(str, Enum):
    """Leaf comparison operator for eligibility predicates."""

    EQ = "eq"
    IN = "in"
    LT = "lt"
    LTE = "lte"
    GT = "gt"
    GTE = "gte"


ScalarValue = Union[str, int, float, bool, None]
PredicateValue = Union[ScalarValue, tuple[ScalarValue, ...]]


@dataclass(frozen=True)
class Benefit:
    """Normalized benefit amount and conditions."""

    label: str | None
    amount_inr: float | None
    period: str | None
    conditions: str | None


@dataclass(frozen=True)
class ApplicationWindow:
    """Normalized application cycle and intake window."""

    cycle: str | None
    status: WindowStatus
    start: date | None
    end: date | None


@dataclass(frozen=True)
class SchemeRecord:
    """Normalized internal representation of a benefit programme."""

    id: str
    name: str | None
    owner: str | None
    level: SchemeLevel
    summary: str | None
    eligibility_text: str | None
    apply_url: str | None
    checked_at: date | None
    review_status: ReviewStatus
    issues: tuple[str, ...]
    aliases: tuple[str, ...]
    jurisdictions: tuple[str, ...]
    categories: tuple[str, ...]
    needs: tuple[str, ...]
    rule_ids: tuple[str, ...]
    document_ids: tuple[str, ...]
    apply_steps: tuple[str, ...]
    source_ids: tuple[str, ...]
    benefits: tuple[Benefit, ...]
    window: ApplicationWindow | None


@dataclass(frozen=True)
class RulePredicate:
    """Leaf eligibility comparison linked optionally to a question."""

    field: str
    op: ComparisonOp
    value: PredicateValue
    unit: str | None
    period: str | None
    question_id: str | None


@dataclass(frozen=True)
class RuleGroup:
    """Composite boolean group of nested rule expressions."""

    op: LogicalOp
    children: tuple[RuleExpression, ...]


RuleExpression = Union[RuleGroup, RulePredicate]


@dataclass(frozen=True)
class EligibilityRule:
    """Normalized eligibility rule attached to a programme."""

    id: str
    scheme_id: str
    expression: RuleExpression
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class QuestionOption:
    """Normalized selectable choice for a guided question."""

    id: str
    labels: Mapping[str, str]

    def __post_init__(self) -> None:
        if not isinstance(self.labels, MappingProxyType):
            object.__setattr__(self, "labels", MappingProxyType(dict(self.labels)))


@dataclass(frozen=True)
class Question:
    """Normalized guided question with multilingual labels and choices."""

    id: str
    field: str
    labels: Mapping[str, str]
    options: tuple[QuestionOption, ...]
    why: Mapping[str, str]

    def __post_init__(self) -> None:
        if not isinstance(self.labels, MappingProxyType):
            object.__setattr__(self, "labels", MappingProxyType(dict(self.labels)))
        if not isinstance(self.why, MappingProxyType):
            object.__setattr__(self, "why", MappingProxyType(dict(self.why)))


@dataclass(frozen=True)
class ChecklistDocument:
    """Normalized document requirement item for a programme."""

    id: str
    scheme_id: str
    label: str | None
    path: ChecklistPath
    requirement: str | None
    trigger_rule_id: str | None
    alternative_group: str | None
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class SourceEntry:
    """Normalized source registry reference."""

    id: str
    url: str


@dataclass(frozen=True)
class EvidenceItem:
    """Normalized provenance fact linking a programme field to a source."""

    id: str
    scheme_id: str
    source_id: str
    field: str
    locator: str
    fact: str


@dataclass(frozen=True)
class RetrievalEntry:
    """Normalized multilingual searchable text entry for a programme."""

    id: str
    scheme_id: str
    language: str
    text: str


@dataclass(frozen=True)
class ResolvedChecklistItem:
    """Checklist document paired with its resolved trigger rule and evidence."""

    document: ChecklistDocument
    trigger_rule: EligibilityRule | None
    evidence: tuple[EvidenceItem, ...]


@dataclass(frozen=True)
class ResolvedSchemeDetail:
    """Complete resolved bundle for a single programme."""

    scheme: SchemeRecord
    rules: tuple[EligibilityRule, ...]
    questions: tuple[Question, ...]
    checklists: tuple[ResolvedChecklistItem, ...]
    evidence: tuple[EvidenceItem, ...]
    sources: tuple[SourceEntry, ...]
    retrieval_entries: tuple[RetrievalEntry, ...]


@dataclass(frozen=True)
class CatalogueMetadata:
    """Provenance and deterministic fingerprint for a loaded catalogue."""

    mode: CatalogueMode
    runtime_dir: Path
    fingerprint: str
    record_counts: Mapping[str, int]

    def __post_init__(self) -> None:
        if not isinstance(self.record_counts, MappingProxyType):
            object.__setattr__(
                self, "record_counts", MappingProxyType(dict(self.record_counts))
            )


@dataclass(frozen=True)
class NormalizedCatalogueData:
    """Internal container returned by runtime adapters to the Catalogue interface."""

    metadata: CatalogueMetadata
    schemes: tuple[SchemeRecord, ...]
    rules: tuple[EligibilityRule, ...]
    questions: tuple[Question, ...]
    checklists: tuple[ChecklistDocument, ...]
    sources: tuple[SourceEntry, ...]
    evidence: tuple[EvidenceItem, ...]
    retrieval_entries: tuple[RetrievalEntry, ...]

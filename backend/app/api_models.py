from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.catalogue import CatalogueMode, ChecklistPath, ReviewStatus, SchemeRecord
from app.guided_search.state import GuidedQuestion, Locale

type SearchMode = Literal["local", "param2"]
type Action = Literal["clarify", "results", "no_match", "manual_review", "unavailable"]
type FieldName = Annotated[str, StringConstraints(min_length=1, max_length=128)]
type AnswerText = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class SearchRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore", allow_inf_nan=False)

    query: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    locale: Locale
    answers: dict[FieldName, AnswerText] = Field(max_length=64)
    skipped_fields: list[FieldName] = Field(max_length=64)
    revision: int = Field(ge=0, le=9_007_199_254_740_991)
    show_results: bool
    edit_field: FieldName | None = None
    typed_reply: "TypedReply | None" = None
    session_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")] | None = None
    catalogue_fingerprint: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None = None


    @field_validator("query")
    @classmethod
    def require_nonblank_query(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Search query must contain text")
        return value


class TypedReply(BaseModel):
    question_id: FieldName
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]


class OptionResponse(BaseModel):
    id: str
    label: str
    labels: dict[str, str] = Field(default_factory=dict)


class QuestionResponse(BaseModel):
    question_id: str
    field: str
    label: str
    why: str
    labels: dict[str, str] = Field(default_factory=dict)
    why_labels: dict[str, str] = Field(default_factory=dict)
    options: list[OptionResponse]
    suggested_option_id: str | None
    current_value: str | None

    @classmethod
    def from_guided_question(cls, question: GuidedQuestion) -> "QuestionResponse":
        return cls(
            question_id=question.question_id, field=question.field, label=question.label,
            why=question.why, suggested_option_id=question.suggested_option_id,
            current_value=question.current_value, labels=question.labels, why_labels=question.why_map,
            options=[OptionResponse(id=option.id, label=option.label, labels=option.labels) for option in question.options],
        )


class EvidenceResponse(BaseModel):
    id: str
    source_id: str
    source_url: str
    field: str
    locator: str
    fact: str


class DocumentResponse(BaseModel):
    id: str
    label: str | None
    path: ChecklistPath
    requirement: str | None
    alternative_group: str | None
    state: Literal["applies", "conditional", "not_applicable"]
    evidence_ids: tuple[str, ...]


class BenefitResponse(BaseModel):
    label: str | None = None
    amount_inr: float | None = None
    period: str | None = None
    conditions: str | None = None


class SchemeResult(BaseModel):
    id: str
    name: str | None
    review_status: ReviewStatus
    reason: str
    match_state: Literal["criteria_met", "needs_answers", "manual_review"]
    document_state: Literal["listed", "conditional", "unknown"]
    documents: list[DocumentResponse]
    evidence: list[EvidenceResponse]
    summary: str | None = None
    eligibility_text: str | None = None
    apply_url: str | None = None
    owner: str | None = None
    level: str | None = None
    jurisdictions: list[str] = Field(default_factory=list)
    window_status: str | None = None
    benefits: list[BenefitResponse] = Field(default_factory=list)
    matched_reasons: list[str] = Field(default_factory=list)


class SchemeDetail(BaseModel):
    catalogue_fingerprint: str
    data_mode: CatalogueMode
    scheme: SchemeRecord
    documents: list[DocumentResponse]
    evidence: list[EvidenceResponse]


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    answers: dict[FieldName, AnswerText] = Field(max_length=64)


class ReadinessRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    held_document_ids: list[str] = Field(default_factory=list, max_length=64)
    answers: dict[FieldName, AnswerText] = Field(default_factory=dict, max_length=64)
    path: Literal["fresh", "renewal"] = "fresh"


class HealthResponse(BaseModel):
    status: Literal["ok"]
    data_mode: CatalogueMode
    search_mode: SearchMode
    catalogue_fingerprint: str | None = None
    catalogue_ready: bool
    search_ready: bool


class SearchResponse(BaseModel):
    catalogue_fingerprint: str | None = None
    data_mode: CatalogueMode
    search_mode: SearchMode
    revision: int
    action: Action
    question: QuestionResponse | None = None
    candidate_count: int = 0
    results: list[SchemeResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confirmed_answers: dict[str, OptionResponse] = Field(default_factory=dict)
    skipped_fields: list[str] = Field(default_factory=list)
    clarification: str | None = None
    clarification_labels: dict[str, str] = Field(default_factory=dict)

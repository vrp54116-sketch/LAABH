"""Typed guided-search state, actions, dependencies, and response models."""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

Locale = Literal["en", "hi", "hi-Latn"]
SUPPORTED_LOCALES: tuple[Locale, ...] = ("en", "hi", "hi-Latn")


class InferredSuggestion(BaseModel):
    """Non-authoritative or explicitly parsed suggestion derived from query text."""

    model_config = ConfigDict(frozen=True)

    field: str
    value: str
    reason: str
    source_phrase: str
    explicit: bool = False


class SearchState(BaseModel):
    """In-memory session search state with stable field keys and monotonic revision."""

    model_config = ConfigDict(frozen=True)

    original_query: str = ""
    locale: Locale = "en"
    confirmed_answers: dict[str, str] = Field(default_factory=dict)
    skipped_questions: list[str] = Field(default_factory=list)
    cleared_fields: list[str] = Field(default_factory=list)
    inferred_suggestions: dict[str, InferredSuggestion] = Field(default_factory=dict)
    editing_question_id: str | None = None
    revision: int = 0
    show_results: bool = False


# Dependency rules: child_field -> (parent_field, allowed_parent_values).
# When parent_field changes to a value outside allowed_parent_values (or is cleared),
# only dependent child_fields are invalidated; independent fields (such as `state`
# domicile, `annual_family_income`, `age`) are preserved.
FIELD_DEPENDENCIES: dict[str, tuple[str, frozenset[str]]] = {
    "accommodation_type": ("expense_type", frozenset({"accommodation", "combined", "living", "both"})),
    "expense_type": ("sector", frozenset({"education"})),
    "education_stage": ("sector", frozenset({"education"})),
}


class NewQueryAction(BaseModel):
    type: Literal["new_query"]
    query: str
    locale: Locale | None = None


class AnswerAction(BaseModel):
    type: Literal["answer"]
    question_id: str
    option_id: str | None = None
    text: str | None = None


class SkipAction(BaseModel):
    type: Literal["skip"]
    question_id: str


class EditAction(BaseModel):
    type: Literal["edit"]
    field: str
    value: str | None = None
    question_id: str | None = None


class ClearAction(BaseModel):
    type: Literal["clear"]
    field: str


class RestartAction(BaseModel):
    type: Literal["restart"]
    locale: Locale | None = None


class ViewResultsAction(BaseModel):
    type: Literal["view_results"]


class SetLocaleAction(BaseModel):
    type: Literal["set_locale"]
    locale: Locale


SearchAction = Annotated[
    Union[
        NewQueryAction,
        AnswerAction,
        SkipAction,
        EditAction,
        ClearAction,
        RestartAction,
        SetLocaleAction,
        ViewResultsAction,
    ],
    Field(discriminator="type"),
]


class GuidedOption(BaseModel):
    id: str
    label: str
    labels: dict[str, str]


class GuidedQuestion(BaseModel):
    question_id: str
    field: str
    label: str
    why: str
    labels: dict[str, str]
    why_map: dict[str, str]
    options: list[GuidedOption]
    suggested_option_id: str | None = None
    current_value: str | None = None


class CandidateDocument(BaseModel):
    document_id: str
    scheme_id: str
    label: str
    path: str
    requirement: str
    trigger_rule_id: str | None = None
    alternative_group: str | None = None
    is_hostel_specific: bool = False
    active: bool = True
    applicable: bool | None = True


class CandidateBenefit(BaseModel):
    label: str | None = None
    amount_inr: float | None = None
    period: str | None = None
    conditions: str | None = None


class CandidateScheme(BaseModel):
    scheme_id: str
    official_name: str
    owner: str | None = None
    level: str
    summary: str | None = None
    eligibility_text: str | None = None
    apply_url: str | None = None
    window_status: str
    review_status: str
    issues: list[str]
    jurisdictions: list[str]
    needs: list[str]
    categories: list[str]
    retrieval_score: float
    match_kind: Literal["exact", "component", "potential"]
    eligibility_status: Literal["eligible", "needs_verification", "incomplete", "excluded"]
    matched_reasons: list[str]
    unmet_reasons: list[str]
    unresolved_fields: list[str]
    benefits: list[CandidateBenefit]
    documents: list[CandidateDocument]


class ResolutionFeedback(BaseModel):
    status: Literal["ok", "skipped", "ambiguous", "unmatched", "no_op"]
    message: str
    supported_options: list[GuidedOption] = Field(default_factory=list)
    matching_option_ids: list[str] = Field(default_factory=list)
    pending_new_query_confirmation: str | None = None
    invalidated_fields: list[str] = Field(default_factory=list)


class TransitionResult(BaseModel):
    state: SearchState
    candidates: list[CandidateScheme]
    excluded_count: int
    active_document_requirements: list[CandidateDocument]
    next_question: GuidedQuestion | None = None
    active_questions: list[GuidedQuestion] = Field(default_factory=list)
    resolution: ResolutionFeedback
    revision: int
    request_id: str | None = None

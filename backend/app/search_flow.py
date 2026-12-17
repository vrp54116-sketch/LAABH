"""Adapt the indexed and guided search engines to the public API."""

from dataclasses import dataclass
from datetime import date
from typing import Collection, Mapping

from app.api_models import (
    BenefitResponse, DocumentResponse, EvidenceResponse, OptionResponse, QuestionResponse, SchemeResult,
    SearchRequest, SearchResponse, TypedReply,
)
from app.catalogue import Catalogue, ChecklistPath
from app.eligibility import evaluate_readiness, evaluate_resolved_scheme, evaluate_rule
from app.eligibility.models import FactAnswer, ReadinessResult, SchemeEvaluationResult
from app.guided_search import GuidedSearchEngine, RetrievalHit, SearchState
from app.guided_search.adaptive import ADAPTIVE_QUESTIONS
from app.guided_search.expense_parser import ExpenseIntent, extract_query_suggestions, parse_expense_intent
from app.guided_search.selector import (
    EXPENSE, RANGES, UNSURE, VIEW_RESULTS, expense_coverage, expense_id, public_question_id, supported_options,
)
from app.guided_search.state import CandidateScheme
from app.search import SchemeSearchEngine


class InvalidAnswer(ValueError):
    pass


@dataclass(frozen=True)
class RankedHits:
    hits: tuple[RetrievalHit, ...]

    def retrieve(
        self, query: str, *, top_k: int | None = None, exclude_terms: tuple[str, ...] = (),
    ) -> list[RetrievalHit]:
        return list(self.hits[:top_k])


def _normalize_range_option(field: str, value: str, allowed: Collection[str]) -> str | None:
    if value in allowed:
        return value
    ranges = RANGES.get(field)
    if not ranges:
        return None
    cleaned = value.replace(",", "").strip()
    if not cleaned.isdigit():
        return None
    numeric = int(cleaned)
    for option_id, (lo, hi) in ranges.items():
        if option_id in allowed and lo <= numeric <= hi:
            return option_id
    return None


def search_state(catalogue: Catalogue, request: SearchRequest) -> SearchState:
    questions = list(catalogue.list_questions())
    known_fields = {q.field for q in questions}
    for spec in ADAPTIVE_QUESTIONS.values():
        if spec.field not in known_fields:
            questions.append(spec.to_question())
            known_fields.add(spec.field)
    options_by_field: dict[str, set[str]] = {}
    for question in questions:
        options_by_field.setdefault(question.field, set()).update(
            option.id for option in supported_options(question)
        )
    answers = {}
    skipped_fields = set(request.skipped_fields)
    show_results = request.show_results
    for field, value in request.answers.items():
        if field not in options_by_field:
            continue
        if value == UNSURE:
            skipped_fields.add(field)
            continue
        if value == VIEW_RESULTS:
            show_results = True
            continue
        if field == EXPENSE:
            value = expense_id(value)
        if value not in options_by_field[field]:
            normalized_range = _normalize_range_option(field, value, options_by_field[field])
            if normalized_range is None:
                raise InvalidAnswer
            value = normalized_range
        answers[field] = value
    editing = next((
        public_question_id(question) for question in questions
        if question.field == request.edit_field and (
            question.field in answers or question.field in skipped_fields
        )
    ), None)
    return SearchState(
        original_query=request.query, locale=request.locale, confirmed_answers=answers,
        skipped_questions=[
            public_question_id(question) for question in questions
            if question.field in skipped_fields and question.field not in answers
        ],
        revision=request.revision, show_results=show_results and editing is None,
        editing_question_id=editing,
    )


def evidence_for(catalogue: Catalogue, scheme_id: str) -> list[EvidenceResponse]:
    sources = {source.id: source.url for source in catalogue.resolve_sources(scheme_id)}
    return [
        EvidenceResponse(
            id=item.id, source_id=item.source_id, source_url=sources[item.source_id],
            field=item.field, locator=item.locator, fact=item.fact,
        )
        for item in catalogue.resolve_evidence(scheme_id)
    ]


def documents_for(
    catalogue: Catalogue, scheme_id: str, answers: dict[str, str],
) -> list[DocumentResponse]:
    checklist = catalogue.resolve_checklists(scheme_id)
    docs = [item.document for item in checklist]
    triggers = {item.trigger_rule.id: item.trigger_rule for item in checklist if item.trigger_rule}
    readiness = [
        result for path in ChecklistPath
        for result in evaluate_readiness(
            docs, path=path, extra_trigger_rules=triggers, answers=answers,
        ).documents
    ]
    return [
        DocumentResponse(
            id=doc.document_id, label=doc.label, path=doc.path, requirement=doc.requirement,
            alternative_group=doc.alternative_group, evidence_ids=doc.evidence_ids,
            state=(
                "not_applicable" if doc.applicable is False
                else "conditional" if doc.applicable is None or (
                    doc.requirement in ("conditional", "alternative") and doc.trigger_rule_id is None
                )
                else "applies"
            ),
        )
        for doc in readiness
    ]


def scheme_result(catalogue: Catalogue, candidate: CandidateScheme) -> SchemeResult:
    scheme_id = candidate.scheme_id
    active = {doc.document_id: doc for doc in candidate.documents}
    documents = []
    for item in catalogue.resolve_checklists(scheme_id):
        doc = item.document
        evaluated = active.get(doc.id)
        documents.append(DocumentResponse(
            id=doc.id, label=doc.label, path=doc.path, requirement=doc.requirement,
            alternative_group=doc.alternative_group, evidence_ids=doc.evidence_ids,
            state=("not_applicable" if evaluated is None else
                   "conditional" if evaluated.applicable is None else "applies"),
        ))
    rules = catalogue.resolve_rules(scheme_id)
    question_fields = {question.field for question in catalogue.resolve_questions_for_scheme(scheme_id)}
    if candidate.eligibility_status == "needs_verification" or not rules or any(
        field not in question_fields for field in candidate.unresolved_fields
    ):
        match_state = "manual_review"
        reason = "The scheme or its recorded criteria need review. Check the scheme details and sources."
    elif candidate.eligibility_status == "eligible":
        match_state = "criteria_met"
        reason = "Your answers match the evaluated criteria. Official verification is still required."
    else:
        match_state = "needs_answers"
        reason = "This scheme matches the search. Some criteria still need answers."
    return SchemeResult(
        id=scheme_id, name=candidate.official_name, review_status=candidate.review_status,
        reason=reason, match_state=match_state, documents=documents,
        document_state=(
            "unknown" if not documents
            else "conditional" if any(doc.state == "conditional" for doc in documents)
            else "listed"
        ),
        evidence=evidence_for(catalogue, scheme_id),
        summary=candidate.summary,
        eligibility_text=candidate.eligibility_text,
        apply_url=candidate.apply_url,
        owner=candidate.owner,
        level=candidate.level,
        jurisdictions=list(candidate.jurisdictions),
        window_status=candidate.window_status,
        benefits=[
            BenefitResponse(
                label=b.label,
                amount_inr=b.amount_inr,
                period=b.period,
                conditions=b.conditions,
            )
            for b in candidate.benefits
        ],
        matched_reasons=list(candidate.matched_reasons),
    )


def run_search(
    catalogue: Catalogue, engine: SchemeSearchEngine, state: SearchState,
    reply: SearchResponse,
    typed_reply: TypedReply | None = None,
) -> SearchResponse:
    indexed = engine.search(state.original_query)
    hits = tuple(RetrievalHit(hit.scheme_id, hit.similarity_score) for hit in indexed.candidates)
    if reply.search_mode == "local":
        parsed = parse_expense_intent(state.original_query)
        if parsed.intent is ExpenseIntent.AMBIGUOUS and not parsed.contextual_both_rejected:
            sector = extract_query_suggestions(state.original_query).get("sector")
            if sector is None or sector.value == "education":
                # General expense words can miss dedicated hostel or fee records in
                # the keyword index (or only retrieve them for another state). Recover
                # all tagged tuition/living education records so jurisdiction filtering
                # still leaves both expense paths available to clarify.
                existing_ids = {hit.scheme_id for hit in hits}
                expense_groups = {frozenset({"tuition"}), frozenset({"living"})}
                hits += tuple(
                    RetrievalHit(scheme.id, 0.0) for scheme in catalogue.list_schemes()
                    if scheme.id not in existing_ids and expense_coverage(scheme) in expense_groups
                )
    if not hits:
        reply.action = "no_match"
        return reply

    guide = GuidedSearchEngine(catalogue, retriever=RankedHits(hits))
    guided = guide.recompute(state)
    if typed_reply is not None:
        question = guided.next_question
        if question is None or question.question_id != typed_reply.question_id:
            raise InvalidAnswer
        choice, reply.clarification_labels = guide.interpret_reply(question, typed_reply.text)
        reply.clarification = reply.clarification_labels.get(state.locale)
        if choice is not None:
            answers = dict(guided.state.confirmed_answers)
            skipped = [qid for qid in guided.state.skipped_questions if qid != question.question_id]
            if choice == UNSURE:
                answers.pop(question.field, None)
                skipped.append(question.question_id)
            else:
                answers[question.field] = choice
            guided = guide.recompute(guided.state.model_copy(update={
                "editing_question_id": None, "confirmed_answers": answers, "skipped_questions": skipped,
            }))

    all_questions = list(catalogue.list_questions())
    known_fields = {q.field for q in all_questions}
    for spec in ADAPTIVE_QUESTIONS.values():
        if spec.field not in known_fields:
            all_questions.append(spec.to_question())
            known_fields.add(spec.field)
    for question in all_questions:
        field = question.field
        if public_question_id(question) in guided.state.skipped_questions:
            reply.skipped_fields.append(field)
        value = guided.state.confirmed_answers.get(field)
        if value is not None:
            option = next((item for item in supported_options(question) if item.id == value), None)
            if option is not None:
                reply.confirmed_answers[field] = OptionResponse(
                    id=value, label=option.labels.get(state.locale) or option.labels.get("en") or value,
                    labels=dict(option.labels),
                )
    reply.candidate_count = len(guided.candidates)
    if guided.next_question is not None:
        reply.action = "clarify"
        reply.question = QuestionResponse.from_guided_question(guided.next_question)
    elif not guided.candidates:
        reply.action = "no_match"
    else:
        reply.results = [scheme_result(catalogue, candidate) for candidate in guided.candidates]
        reply.action = (
            "manual_review" if all(result.match_state == "manual_review" for result in reply.results)
            else "results"
        )
    return reply


def _coerce_answers(answers: Mapping[str, str]) -> dict[str, FactAnswer]:
    """Wrap confirmed string answers as FactAnswer inputs for rule evaluation."""
    facts = {}
    for field, value in answers.items():
        field_ranges = RANGES.get(field, {})
        if value not in field_ranges and field_ranges:
            mapped = _normalize_range_option(field, value, field_ranges.keys())
            if mapped is not None:
                value = mapped
        interval = field_ranges.get(value)
        unit = period = None
        if interval is not None:
            if field == "annual_family_income":
                unit, period = ("INR", "year")
            elif field == "family_annual_income":
                unit, period = ("INR", "annual")
            else:
                unit, period = ("years", None)
        facts[field] = FactAnswer(value=value, unit=unit, period=period, integer_interval=interval)
    return facts


def scheme_evaluation(
    catalogue: Catalogue,
    scheme_id: str,
    answers: Mapping[str, str],
    *,
    path: ChecklistPath = ChecklistPath.FRESH,
    documents_held: Collection[str] | None = None,
) -> SchemeEvaluationResult:
    """Fully evaluate one scheme: rules, conditions, availability, readiness, evidence.

    Keeps the intake window separate from personal conditions and never guesses at
    unresolved facts.
    """
    detail = catalogue.resolve_scheme_detail(scheme_id)
    return evaluate_resolved_scheme(
        detail,
        _coerce_answers(answers),
        documents_held=documents_held,
        checklist_path=path,
        as_of=date.today(),
    )


def readiness_for(
    catalogue: Catalogue,
    scheme_id: str,
    held_document_ids: Collection[str],
    answers: Mapping[str, str],
    *,
    path: ChecklistPath = ChecklistPath.FRESH,
) -> ReadinessResult:
    """Document readiness for one scheme on a given path with held documents in memory.

    A conditional document whose trigger rule has unanswered facts is reported as
    not-yet-applicable, never as missing.
    """
    detail = catalogue.resolve_scheme_detail(scheme_id)
    evidence_map = {item.id: item for item in detail.evidence}
    source_map = {item.id: item for item in detail.sources}
    facts = _coerce_answers(answers)
    rule_results = {
        rule_res.rule_id: rule_res
        for rule_res in (
            evaluate_rule(
                rule, facts,
                evidence_map=evidence_map, source_map=source_map,
            )
            for rule in detail.rules
        )
    }
    return evaluate_readiness(
        tuple(item.document for item in detail.checklists),
        path=path,
        documents_held=held_document_ids,
        rule_results_by_id=rule_results,
        answers=facts,
        evidence_map=evidence_map,
        source_map=source_map,
    )

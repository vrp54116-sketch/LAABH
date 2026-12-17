"""Single Python catalogue interface built exclusively over normalized types."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

from app.catalogue.adapters import load_runtime_data
from app.catalogue.errors import RecordNotFoundError
from app.catalogue.models import (
    CatalogueMetadata,
    CatalogueMode,
    ChecklistDocument,
    EligibilityRule,
    EvidenceItem,
    NormalizedCatalogueData,
    Question,
    QuestionOption,
    ResolvedChecklistItem,
    ResolvedSchemeDetail,
    RetrievalEntry,
    RuleExpression,
    RuleGroup,
    SchemeLevel,
    SchemeRecord,
    SourceEntry,
    WindowStatus,
)


def _collect_question_ids(expr: RuleExpression, seen: set[str], ordered: list[str]) -> None:
    if isinstance(expr, RuleGroup):
        for child in expr.children:
            _collect_question_ids(child, seen, ordered)
        return
    if expr.question_id is not None and expr.question_id not in seen:
        seen.add(expr.question_id)
        ordered.append(expr.question_id)


class Catalogue:
    """Read-only interface for listing, lookup, and resolution over normalized records."""

    def __init__(self, data: NormalizedCatalogueData) -> None:
        self._metadata = data.metadata
        self._schemes = data.schemes
        self._rules = data.rules
        self._questions = data.questions
        self._checklists = data.checklists
        self._sources = data.sources
        self._evidence = data.evidence
        self._retrieval_entries = data.retrieval_entries

        self._scheme_by_id: dict[str, SchemeRecord] = {s.id: s for s in data.schemes}
        self._rule_by_id: dict[str, EligibilityRule] = {r.id: r for r in data.rules}
        self._question_by_id: dict[str, Question] = {q.id: q for q in data.questions}
        self._doc_by_id: dict[str, ChecklistDocument] = {d.id: d for d in data.checklists}
        self._source_by_id: dict[str, SourceEntry] = {s.id: s for s in data.sources}
        self._evidence_by_id: dict[str, EvidenceItem] = {e.id: e for e in data.evidence}

        self._rules_by_scheme: dict[str, tuple[EligibilityRule, ...]] = {}
        self._docs_by_scheme: dict[str, tuple[ChecklistDocument, ...]] = {}
        self._evidence_by_scheme: dict[str, tuple[EvidenceItem, ...]] = {}
        self._retrieval_by_scheme: dict[str, tuple[RetrievalEntry, ...]] = {}

        for scheme in data.schemes:
            self._rules_by_scheme[scheme.id] = tuple(
                r for r in data.rules if r.scheme_id == scheme.id
            )
            self._docs_by_scheme[scheme.id] = tuple(
                d for d in data.checklists if d.scheme_id == scheme.id
            )
            self._evidence_by_scheme[scheme.id] = tuple(
                e for e in data.evidence if e.scheme_id == scheme.id
            )
            self._retrieval_by_scheme[scheme.id] = tuple(
                t for t in data.retrieval_entries if t.scheme_id == scheme.id
            )

    @classmethod
    def load(
        cls,
        mode: CatalogueMode | str = CatalogueMode.SAMPLE,
        project_root: Path | None = None,
    ) -> Catalogue:
        """Load a catalogue from the specified mode ('sample' or 'real')."""
        return cls(load_runtime_data(mode=mode, project_root=project_root))

    @property
    def mode(self) -> CatalogueMode:
        return self._metadata.mode

    @property
    def metadata(self) -> CatalogueMetadata:
        return self._metadata

    @property
    def fingerprint(self) -> str:
        return self._metadata.fingerprint

    @property
    def record_counts(self) -> Mapping[str, int]:
        return self._metadata.record_counts

    # --- Listing ---

    def list_schemes(
        self,
        *,
        level: SchemeLevel | str | None = None,
        jurisdiction: str | None = None,
        category: str | None = None,
        need: str | None = None,
        window_status: WindowStatus | str | None = None,
    ) -> tuple[SchemeRecord, ...]:
        """List normalized schemes, optionally filtered by normalized attributes."""
        target_level = SchemeLevel(level) if level is not None else None
        target_window = WindowStatus(window_status) if window_status is not None else None

        results: list[SchemeRecord] = []
        for scheme in self._schemes:
            if target_level is not None and scheme.level is not target_level:
                continue
            if jurisdiction is not None and jurisdiction not in scheme.jurisdictions:
                continue
            if category is not None and category not in scheme.categories:
                continue
            if need is not None and need not in scheme.needs:
                continue
            if target_window is not None:
                if scheme.window is None or scheme.window.status is not target_window:
                    continue
            results.append(scheme)
        return tuple(results)

    def list_questions(self) -> tuple[Question, ...]:
        return self._questions

    def list_rules(self) -> tuple[EligibilityRule, ...]:
        return self._rules

    def list_checklists(self) -> tuple[ChecklistDocument, ...]:
        return self._checklists

    def list_sources(self) -> tuple[SourceEntry, ...]:
        return self._sources

    def list_evidence(self) -> tuple[EvidenceItem, ...]:
        return self._evidence

    def list_retrieval_entries(
        self,
        *,
        scheme_id: str | None = None,
        language: str | None = None,
    ) -> tuple[RetrievalEntry, ...]:
        if scheme_id is not None:
            self.require_scheme(scheme_id)
            pool = self._retrieval_by_scheme[scheme_id]
        else:
            pool = self._retrieval_entries

        if language is None:
            return pool
        return tuple(entry for entry in pool if entry.language == language)

    # --- Finding by ID ---

    def get_scheme(self, scheme_id: str) -> SchemeRecord | None:
        return self._scheme_by_id.get(scheme_id)

    def require_scheme(self, scheme_id: str) -> SchemeRecord:
        scheme = self._scheme_by_id.get(scheme_id)
        if scheme is None:
            raise RecordNotFoundError(f"Unknown scheme ID: {scheme_id!r}.")
        return scheme

    def get_rule(self, rule_id: str) -> EligibilityRule | None:
        return self._rule_by_id.get(rule_id)

    def get_question(self, question_id: str) -> Question | None:
        return self._question_by_id.get(question_id)

    def get_document(self, document_id: str) -> ChecklistDocument | None:
        return self._doc_by_id.get(document_id)

    def get_evidence(self, evidence_id: str) -> EvidenceItem | None:
        return self._evidence_by_id.get(evidence_id)

    def get_source(self, source_id: str) -> SourceEntry | None:
        return self._source_by_id.get(source_id)

    # --- Resolving relationships ---

    def resolve_rules(self, scheme_id: str) -> tuple[EligibilityRule, ...]:
        """Return all normalized eligibility rules associated with scheme_id."""
        self.require_scheme(scheme_id)
        return self._rules_by_scheme[scheme_id]

    def resolve_question_choices(self, question_id: str) -> tuple[QuestionOption, ...]:
        """Return the ordered choices for a question ID."""
        question = self._question_by_id.get(question_id)
        if question is None:
            raise RecordNotFoundError(f"Unknown question ID: {question_id!r}.")
        return question.options

    def resolve_questions_for_scheme(self, scheme_id: str) -> tuple[Question, ...]:
        """Return the deduplicated questions referenced by a scheme's rules."""
        rules = self.resolve_rules(scheme_id)
        seen: set[str] = set()
        ordered_ids: list[str] = []
        for rule in rules:
            _collect_question_ids(rule.expression, seen, ordered_ids)
        return tuple(self._question_by_id[qid] for qid in ordered_ids)

    def resolve_checklists(self, scheme_id: str) -> tuple[ResolvedChecklistItem, ...]:
        """Return checklist items for scheme_id with resolved trigger rules and evidence."""
        self.require_scheme(scheme_id)
        items: list[ResolvedChecklistItem] = []
        for doc in self._docs_by_scheme[scheme_id]:
            trigger_rule = (
                self._rule_by_id[doc.trigger_rule_id]
                if doc.trigger_rule_id is not None
                else None
            )
            ev_items = tuple(self._evidence_by_id[eid] for eid in doc.evidence_ids)
            items.append(
                ResolvedChecklistItem(
                    document=doc,
                    trigger_rule=trigger_rule,
                    evidence=ev_items,
                )
            )
        return tuple(items)

    def resolve_evidence(
        self,
        scheme_id: str,
        *,
        rule_id: str | None = None,
        document_id: str | None = None,
    ) -> tuple[EvidenceItem, ...]:
        """Resolve evidence items for a scheme, optionally scoped to a rule or document."""
        self.require_scheme(scheme_id)
        if rule_id is not None:
            rule = self._rule_by_id.get(rule_id)
            if rule is None or rule.scheme_id != scheme_id:
                raise RecordNotFoundError(
                    f"Rule {rule_id!r} not found for scheme {scheme_id!r}."
                )
            return tuple(self._evidence_by_id[eid] for eid in rule.evidence_ids)

        if document_id is not None:
            doc = self._doc_by_id.get(document_id)
            if doc is None or doc.scheme_id != scheme_id:
                raise RecordNotFoundError(
                    f"Document {document_id!r} not found for scheme {scheme_id!r}."
                )
            return tuple(self._evidence_by_id[eid] for eid in doc.evidence_ids)

        return self._evidence_by_scheme[scheme_id]

    def resolve_sources(self, scheme_id: str) -> tuple[SourceEntry, ...]:
        """Resolve unique source registry entries referenced by scheme_id and its evidence."""
        scheme = self.require_scheme(scheme_id)
        seen: set[str] = set()
        ordered: list[SourceEntry] = []
        for src_id in scheme.source_ids:
            if src_id not in seen:
                seen.add(src_id)
                ordered.append(self._source_by_id[src_id])
        for ev in self._evidence_by_scheme[scheme_id]:
            if ev.source_id not in seen:
                seen.add(ev.source_id)
                ordered.append(self._source_by_id[ev.source_id])
        return tuple(ordered)

    def resolve_scheme_detail(self, scheme_id: str) -> ResolvedSchemeDetail:
        """Resolve a complete normalized bundle for scheme_id."""
        scheme = self.require_scheme(scheme_id)
        return ResolvedSchemeDetail(
            scheme=scheme,
            rules=self.resolve_rules(scheme_id),
            questions=self.resolve_questions_for_scheme(scheme_id),
            checklists=self.resolve_checklists(scheme_id),
            evidence=self.resolve_evidence(scheme_id),
            sources=self.resolve_sources(scheme_id),
            retrieval_entries=self._retrieval_by_scheme[scheme_id],
        )


def load_catalogue(
    mode: CatalogueMode | str = CatalogueMode.SAMPLE,
    project_root: Path | None = None,
) -> Catalogue:
    """Load the LAABH catalogue for the requested mode."""
    return Catalogue.load(mode=mode, project_root=project_root)

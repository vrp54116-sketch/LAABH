from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from app.catalogue import (
    ApplicationWindow,
    Benefit,
    CatalogueMode,
    ChecklistDocument,
    ChecklistPath,
    ComparisonOp,
    EligibilityRule,
    EvidenceItem,
    LogicalOp,
    ReviewStatus,
    RuleGroup,
    RulePredicate,
    SchemeLevel,
    SchemeRecord,
    SourceEntry,
    WindowStatus,
    load_catalogue,
)
from app.eligibility import (
    AvailabilityStatus,
    CombinationRestriction,
    ConditionReasonCode,
    ConditionStatus,
    DateContext,
    DecisionLabel,
    FactAnswer,
    GroupSpec,
    PredicateSpec,
    ReadinessStatus,
    RuleException,
    RuleSpec,
    evaluate_expression,
    evaluate_resolved_scheme,
    evaluate_rule,
    evaluate_scheme,
    evaluate_scheme_bundle,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_scheme(
    scheme_id: str = "TEST-FICT-001",
    *,
    jurisdictions: tuple[str, ...] = ("Gujarat",),
    window: ApplicationWindow | None = None,
    issues: tuple[str, ...] = (),
    benefits: tuple[Benefit, ...] = (),
) -> SchemeRecord:
    return SchemeRecord(
        id=scheme_id,
        name=f"Fictional Scheme {scheme_id} [SAMPLE]",
        owner="Sample Authority",
        level=SchemeLevel.STATE,
        summary="Fictional test scheme.",
        eligibility_text="Fictional eligibility text.",
        apply_url="https://sample-portal.laabh.invalid/apply/test",
        checked_at=date(2026, 12, 1),
        review_status=ReviewStatus.SAMPLE,
        issues=issues,
        aliases=(),
        jurisdictions=jurisdictions,
        categories=("education",),
        needs=("tuition",),
        rule_ids=(),
        document_ids=(),
        apply_steps=(),
        source_ids=("TEST-SRC-1",),
        benefits=benefits,
        window=window
        or ApplicationWindow(
            cycle="2026-2027",
            status=WindowStatus.OPEN,
            start=date(2026, 8, 1),
            end=date(2027, 1, 31),
        ),
    )


def _make_evidence(
    evidence_id: str = "TEST-EVID-F1",
    scheme_id: str = "TEST-FICT-001",
    source_id: str = "TEST-SRC-1",
    field: str = "eligibility",
) -> tuple[list[EvidenceItem], list[SourceEntry]]:
    ev = EvidenceItem(
        id=evidence_id,
        scheme_id=scheme_id,
        source_id=source_id,
        field=field,
        locator="Circular Sec. 2",
        fact="Fictional rule evidence.",
    )
    src = SourceEntry(
        id=source_id,
        url="https://sample-docs.laabh.invalid/circulars/fictional",
    )
    return [ev], [src]


# --- 1. Three-valued logic for nested all / any / none ---


@pytest.mark.parametrize(
    ("op", "answers", "expected"),
    [
        # ALL: failure dominates; otherwise unknown leaves group unknown
        (LogicalOp.ALL, {"a": 1, "b": 1}, ConditionStatus.PASS),
        (LogicalOp.ALL, {"a": 1}, ConditionStatus.UNKNOWN),
        (LogicalOp.ALL, {"a": 1, "b": 2}, ConditionStatus.FAIL),
        (LogicalOp.ALL, {"b": 2}, ConditionStatus.FAIL),
        # ANY: one pass suffices; otherwise unknown unless all fail
        (LogicalOp.ANY, {"a": 1, "b": 2}, ConditionStatus.PASS),
        (LogicalOp.ANY, {"a": 1}, ConditionStatus.PASS),
        (LogicalOp.ANY, {"b": 2}, ConditionStatus.UNKNOWN),
        (LogicalOp.ANY, {"a": 2, "b": 2}, ConditionStatus.FAIL),
        # NONE: three-valued negation of ANY (NOR)
        (LogicalOp.NONE, {"a": 2, "b": 2}, ConditionStatus.PASS),
        (LogicalOp.NONE, {"a": 2}, ConditionStatus.UNKNOWN),
        (LogicalOp.NONE, {"a": 1}, ConditionStatus.FAIL),
        (LogicalOp.NONE, {"a": 1, "b": 2}, ConditionStatus.FAIL),
    ],
)
def test_three_valued_group_logic(
    op: LogicalOp, answers: dict[str, int], expected: ConditionStatus
) -> None:
    expr = RuleGroup(
        op=op,
        children=(
            RulePredicate("a", ComparisonOp.EQ, 1, None, None, None),
            RulePredicate("b", ComparisonOp.EQ, 1, None, None, None),
        ),
    )
    result = evaluate_expression(expr, answers, rule_id="TEST-RULE-3VAL")
    assert result.status is expected


def test_nested_all_any_none_groups() -> None:
    # all( state == "Gujarat", any(stage == "college", stage == "vocational"), none(already_receiving == True, blacklisted == True) )
    expr = RuleGroup(
        op=LogicalOp.ALL,
        children=(
            RulePredicate("state", ComparisonOp.EQ, "Gujarat", None, None, "Q-STATE"),
            RuleGroup(
                op=LogicalOp.ANY,
                children=(
                    RulePredicate("stage", ComparisonOp.EQ, "college", None, None, None),
                    RulePredicate("stage", ComparisonOp.EQ, "vocational", None, None, None),
                ),
            ),
            RuleGroup(
                op=LogicalOp.NONE,
                children=(
                    RulePredicate("already_receiving", ComparisonOp.EQ, True, None, None, None),
                    RulePredicate("blacklisted", ComparisonOp.EQ, True, None, None, None),
                ),
            ),
        ),
    )

    # All resolved cleanly -> pass
    res_pass = evaluate_expression(
        expr,
        {
            "state": "Gujarat",
            "stage": "college",
            "already_receiving": False,
            "blacklisted": False,
        },
    )
    assert res_pass.status is ConditionStatus.PASS

    # Unknown inside 'none' (blacklisted missing, already_receiving False) -> 'none' is unknown -> 'all' is unknown
    res_unknown = evaluate_expression(
        expr,
        {"state": "Gujarat", "stage": "vocational", "already_receiving": False},
    )
    assert res_unknown.status is ConditionStatus.UNKNOWN

    # One excluded condition True inside 'none' -> 'none' fails -> 'all' fails even if another branch is unknown
    res_fail = evaluate_expression(
        expr,
        {"stage": "college", "already_receiving": True},
    )
    assert res_fail.status is ConditionStatus.FAIL


# --- 2. Inclusive annual income limit of INR 100,000 + missing period ---


@pytest.mark.parametrize(
    ("income", "expected_status", "expected_decision"),
    [
        (99_999, ConditionStatus.PASS, DecisionLabel.POTENTIAL_MATCH),
        (100_000, ConditionStatus.PASS, DecisionLabel.POTENTIAL_MATCH),
        (100_001, ConditionStatus.FAIL, DecisionLabel.CRITERION_NOT_MET),
    ],
)
def test_inclusive_annual_income_limit_100000(
    income: int,
    expected_status: ConditionStatus,
    expected_decision: DecisionLabel,
) -> None:
    scheme = _make_scheme()
    ev, src = _make_evidence()
    rule = EligibilityRule(
        id="TEST-RULE-INC-100K",
        scheme_id=scheme.id,
        expression=RulePredicate(
            field="annual_family_income",
            op=ComparisonOp.LTE,
            value=100_000,
            unit="INR",
            period="year",
            question_id="TEST-Q-INCOME",
        ),
        evidence_ids=("TEST-EVID-F1",),
    )

    result = evaluate_scheme(
        scheme,
        [rule],
        {"annual_family_income": income},
        evidence=ev,
        sources=src,
    )
    assert result.decision is expected_decision
    assert result.conditions[0].status is expected_status
    assert result.conditions[0].unit == "INR"
    assert result.conditions[0].period == "year"
    assert result.conditions[0].evidence_ids == ("TEST-EVID-F1",)
    assert result.missing_fields == ()


def test_missing_period_on_income_rule_requires_official_review() -> None:
    scheme = _make_scheme()
    ev, src = _make_evidence()
    rule = EligibilityRule(
        id="TEST-RULE-INC-MISSING-PERIOD",
        scheme_id=scheme.id,
        expression=RulePredicate(
            field="annual_family_income",
            op=ComparisonOp.LTE,
            value=100_000,
            unit="INR",
            period=None,
            question_id="TEST-Q-INCOME",
        ),
        evidence_ids=("TEST-EVID-F1",),
    )

    # Even with income=99,999, evaluator must never guess whether limit is annual or monthly.
    result = evaluate_scheme(
        scheme,
        [rule],
        {"annual_family_income": 99_999},
        evidence=ev,
        sources=src,
    )
    assert result.decision is DecisionLabel.OFFICIAL_REVIEW_NEEDED
    assert result.conditions[0].status is ConditionStatus.UNKNOWN
    assert result.conditions[0].reason_code is ConditionReasonCode.MISSING_PERIOD
    assert result.conditions[0].manual_review_required is True
    assert result.manual_review_required is True
    assert "missing_period" in result.review_reasons
    assert result.official_references[0].url == "https://sample-docs.laabh.invalid/circulars/fictional"


def test_structured_answer_missing_or_mismatched_period() -> None:
    scheme = _make_scheme()
    ev, src = _make_evidence()
    rule = EligibilityRule(
        id="TEST-RULE-INC-YEAR",
        scheme_id=scheme.id,
        expression=RulePredicate(
            field="annual_family_income",
            op=ComparisonOp.LTE,
            value=100_000,
            unit="INR",
            period="year",
            question_id="TEST-Q-INCOME",
        ),
        evidence_ids=("TEST-EVID-F1",),
    )

    missing_period_ans = evaluate_scheme(
        scheme,
        [rule],
        {"annual_family_income": FactAnswer(value=99_999, unit="INR", period=None)},
        evidence=ev,
        sources=src,
    )
    assert missing_period_ans.decision is DecisionLabel.MORE_INFO_NEEDED
    assert missing_period_ans.conditions[0].reason_code is ConditionReasonCode.MISSING_PERIOD
    assert missing_period_ans.missing_fields == ("annual_family_income",)

    mismatched_period_ans = evaluate_scheme(
        scheme,
        [rule],
        {"annual_family_income": FactAnswer(value=10_000, unit="INR", period="month")},
        evidence=ev,
        sources=src,
    )
    assert mismatched_period_ans.decision is DecisionLabel.MORE_INFO_NEEDED
    assert mismatched_period_ans.conditions[0].reason_code is ConditionReasonCode.PERIOD_MISMATCH


# --- 3. Strict limits & unknown domicile ---


@pytest.mark.parametrize(
    ("op", "threshold", "val", "expected"),
    [
        (ComparisonOp.LT, 100_000, 99_999, ConditionStatus.PASS),
        (ComparisonOp.LT, 100_000, 100_000, ConditionStatus.FAIL),
        (ComparisonOp.LT, 100_000, 100_001, ConditionStatus.FAIL),
        (ComparisonOp.GT, 0, 0, ConditionStatus.FAIL),
        (ComparisonOp.GT, 0, 1, ConditionStatus.PASS),
        (ComparisonOp.GTE, 60, 59, ConditionStatus.FAIL),
        (ComparisonOp.GTE, 60, 60, ConditionStatus.PASS),
    ],
)
def test_strict_and_lower_limits(
    op: ComparisonOp, threshold: int, val: int, expected: ConditionStatus
) -> None:
    pred = RulePredicate(
        field="metric",
        op=op,
        value=threshold,
        unit="years",
        period=None,
        question_id=None,
    )
    res = evaluate_expression(pred, {"metric": val})
    assert res.status is expected


def test_unknown_domicile_returns_more_info_needed() -> None:
    scheme = _make_scheme(jurisdictions=("Rajasthan",))
    ev, src = _make_evidence()
    rule = EligibilityRule(
        id="TEST-RULE-DOM",
        scheme_id=scheme.id,
        expression=RuleGroup(
            op=LogicalOp.ALL,
            children=(
                RulePredicate("domicile", ComparisonOp.EQ, "Rajasthan", None, None, "TEST-Q-STATE"),
                RulePredicate("age", ComparisonOp.LTE, 25, "years", None, "TEST-Q-AGE"),
            ),
        ),
        evidence_ids=("TEST-EVID-F1",),
    )

    result = evaluate_scheme(
        scheme,
        [rule],
        {"age": 20},  # domicile omitted
        evidence=ev,
        sources=src,
    )
    assert result.decision is DecisionLabel.MORE_INFO_NEEDED
    assert result.residence.status is ConditionStatus.UNKNOWN
    assert result.residence.missing_field == "domicile"
    assert result.missing_fields == ("domicile",)
    assert result.missing_question_ids == ("TEST-Q-STATE",)
    dom_cond = next(c for c in result.conditions if c.field == "domicile")
    assert dom_cond.status is ConditionStatus.UNKNOWN
    assert dom_cond.reason_code is ConditionReasonCode.UNKNOWN_RESIDENCE


# --- 4. Missing certificate affects readiness separately from eligibility ---


def test_missing_certificate_affects_readiness_not_eligibility() -> None:
    scheme = _make_scheme()
    ev, src = _make_evidence()
    rule = EligibilityRule(
        id="TEST-RULE-CERT",
        scheme_id=scheme.id,
        expression=RulePredicate(
            field="state",
            op=ComparisonOp.EQ,
            value="Gujarat",
            unit=None,
            period=None,
            question_id="TEST-Q-STATE",
        ),
        evidence_ids=("TEST-EVID-F1",),
    )
    docs = [
        ChecklistDocument(
            id="TEST-DOC-CERT",
            scheme_id=scheme.id,
            label="Domicile certificate (Sample)",
            path=ChecklistPath.FRESH,
            requirement="mandatory",
            trigger_rule_id=None,
            alternative_group=None,
            evidence_ids=("TEST-EVID-F1",),
        )
    ]

    missing_cert_res = evaluate_scheme(
        scheme,
        [rule],
        {"state": "Gujarat"},
        checklists=docs,
        documents_held=(),
        evidence=ev,
        sources=src,
    )
    assert missing_cert_res.decision is DecisionLabel.POTENTIAL_MATCH
    assert missing_cert_res.eligibility_status is ConditionStatus.PASS
    assert missing_cert_res.readiness.status is ReadinessStatus.MISSING_DOCUMENTS
    assert missing_cert_res.readiness.missing_document_ids == ("TEST-DOC-CERT",)

    ready_res = evaluate_scheme(
        scheme,
        [rule],
        {"state": "Gujarat"},
        checklists=docs,
        documents_held={"TEST-DOC-CERT"},
        evidence=ev,
        sources=src,
    )
    assert ready_res.decision is DecisionLabel.POTENTIAL_MATCH
    assert ready_res.readiness.status is ReadinessStatus.READY
    assert ready_res.readiness.missing_document_ids == ()


# --- 5. Never execute code, unsupported operators, exceptions, subject, date_context ---


def test_never_executes_code_and_surfaces_unsupported_operator_with_reference() -> None:
    scheme = _make_scheme()
    ev, src = _make_evidence()
    malicious_rule = {
        "rule_id": "TEST-RULE-UNSAFE",
        "scheme_id": scheme.id,
        "expression": {
            "field": "income",
            "op": "__import__('os').system('echo should_never_run')",
            "value": "eval('1+1')",
            "unit": "INR",
            "period": "year",
            "question_id": None,
        },
        "evidence_ids": ["TEST-EVID-F1"],
    }

    result = evaluate_scheme(
        scheme,
        [malicious_rule],
        {"income": 50_000},
        evidence=ev,
        sources=src,
    )
    assert result.decision is DecisionLabel.OFFICIAL_REVIEW_NEEDED
    assert result.manual_review_required is True
    assert len(result.unresolved_conditions) == 1
    unresolved = result.unresolved_conditions[0]
    assert unresolved.status is ConditionStatus.UNKNOWN
    assert unresolved.reason_code is ConditionReasonCode.UNSUPPORTED_OPERATOR
    assert unresolved.official_references[0].source_id == "TEST-SRC-1"
    assert unresolved.official_references[0].url == "https://sample-docs.laabh.invalid/circulars/fictional"


def test_bool_and_nan_do_not_coerce_as_numbers() -> None:
    pred = RulePredicate("age", ComparisonOp.LTE, 16, "years", None, None)
    assert evaluate_expression(pred, {"age": True}).status is ConditionStatus.UNKNOWN
    assert evaluate_expression(pred, {"age": float("nan")}).status is ConditionStatus.UNKNOWN
    assert evaluate_expression(pred, {"age": float("inf")}).status is ConditionStatus.UNKNOWN


def test_keeps_subject_exceptions_and_date_context() -> None:
    scheme = _make_scheme()
    ev, src = _make_evidence()
    rule = RuleSpec(
        id="TEST-RULE-CTX",
        scheme_id=scheme.id,
        subject="household",
        exceptions=(
            RuleException(
                id="EXC-1",
                description="Seasonal income adjustment requires nodal officer verification.",
                condition=None,
                effect="manual_review",
            ),
        ),
        date_context=DateContext(
            effective_from=date(2026, 4, 1),
            effective_to=date(2027, 3, 31),
        ),
        expression=PredicateSpec(
            field="annual_family_income",
            op=ComparisonOp.LTE,
            value=100_000,
            unit="INR",
            period="year",
            question_id="TEST-Q-INCOME",
        ),
        evidence_ids=("TEST-EVID-F1",),
    )

    res = evaluate_scheme(
        scheme,
        [rule],
        {"annual_family_income": 80_000},
        evidence=ev,
        sources=src,
        as_of=date(2026, 12, 17),
    )
    assert res.decision is DecisionLabel.OFFICIAL_REVIEW_NEEDED
    assert res.unhandled_exceptions == (
        "Seasonal income adjustment requires nodal officer verification.",
    )
    cond = res.conditions[0]
    assert cond.subject == "household"
    assert cond.unit == "INR"
    assert cond.period == "year"
    assert cond.date_context is not None
    assert cond.date_context.as_of == date(2026, 12, 17)
    assert cond.reason_code is ConditionReasonCode.UNHANDLED_EXCEPTION

    # Subject mismatch without unhandled exceptions
    rule_no_exc = RuleSpec(
        id="TEST-RULE-SUBJ",
        scheme_id=scheme.id,
        subject="household",
        expression=PredicateSpec(
            field="annual_family_income",
            op=ComparisonOp.LTE,
            value=100_000,
            unit="INR",
            period="year",
        ),
        evidence_ids=("TEST-EVID-F1",),
    )
    subj_mismatch = evaluate_scheme(
        scheme,
        [rule_no_exc],
        {
            "annual_family_income": FactAnswer(
                value=80_000, unit="INR", period="year", subject="applicant"
            )
        },
        evidence=ev,
        sources=src,
    )
    assert subj_mismatch.decision is DecisionLabel.MORE_INFO_NEEDED
    assert subj_mismatch.conditions[0].reason_code is ConditionReasonCode.SUBJECT_MISMATCH


# --- 6. Separate treatment: unrecognized units, missing evidence, expired window ---


def test_treats_unrecognized_unit_and_missing_evidence_separately() -> None:
    scheme = _make_scheme()
    ev, src = _make_evidence(evidence_id="TEST-EVID-EXISTS")

    rule_bad_unit = RuleSpec(
        id="TEST-RULE-UNIT",
        scheme_id=scheme.id,
        expression=PredicateSpec(
            field="land_area",
            op=ComparisonOp.LTE,
            value=5,
            unit="bigha_local",
            period=None,
        ),
        evidence_ids=("TEST-EVID-EXISTS",),
    )
    unit_res = evaluate_scheme(
        scheme, [rule_bad_unit], {"land_area": 2}, evidence=ev, sources=src
    )
    assert unit_res.decision is DecisionLabel.OFFICIAL_REVIEW_NEEDED
    assert unit_res.unrecognized_units == ("bigha_local",)
    assert "unrecognized_unit" in unit_res.review_reasons
    assert "missing_evidence" not in unit_res.review_reasons

    rule_missing_ev = EligibilityRule(
        id="TEST-RULE-NO-EV",
        scheme_id=scheme.id,
        expression=RulePredicate("state", ComparisonOp.EQ, "Gujarat", None, None, None),
        evidence_ids=("TEST-EVID-MISSING",),
    )
    ev_res = evaluate_scheme(
        scheme, [rule_missing_ev], {"state": "Gujarat"}, evidence=ev, sources=src
    )
    assert ev_res.decision is DecisionLabel.OFFICIAL_REVIEW_NEEDED
    assert ev_res.conditions[0].status is ConditionStatus.PASS
    assert ev_res.missing_evidence_ids == ("TEST-EVID-MISSING",)
    assert "missing_evidence" in ev_res.review_reasons


def test_closed_deadline_changes_availability_not_qualification() -> None:
    catalogue = load_catalogue(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    detail = catalogue.resolve_scheme_detail("TEST-009")

    result = evaluate_resolved_scheme(
        detail,
        {"expense_type": "tuition", "state": "Gujarat"},
        as_of=date(2026, 12, 17),
    )
    assert result.decision is DecisionLabel.POTENTIAL_MATCH
    assert result.eligibility_status is ConditionStatus.PASS
    assert all(c.status is ConditionStatus.PASS for c in result.conditions)
    assert result.availability.status is AvailabilityStatus.CLOSED
    assert result.availability.expired is True
    assert result.availability.is_available is False


# --- 7. Alternative proof group & combination restriction (fixture integration) ---


def test_alternative_proof_group_hostel_proof() -> None:
    catalogue = load_catalogue(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    detail = catalogue.resolve_scheme_detail("TEST-007")
    answers = {
        "expense_type": "accommodation",
        "accommodation_type": "private_hostel",
        "state": "Gujarat",
        "rent_paid_monthly": 2500,
    }

    # Holding rent agreement (TEST-DOC-009) satisfies HOSTEL_PROOF
    with_rent_doc = evaluate_resolved_scheme(
        detail,
        answers,
        documents_held={"TEST-DOC-008", "TEST-DOC-009"},
        as_of=date(2026, 12, 17),
    )
    assert with_rent_doc.decision is DecisionLabel.POTENTIAL_MATCH
    assert with_rent_doc.readiness.status is ReadinessStatus.READY
    grp_rent = with_rent_doc.readiness.alternative_groups[0]
    assert grp_rent.group_id == "HOSTEL_PROOF"
    assert grp_rent.satisfied is True
    assert grp_rent.satisfied_by == ("TEST-DOC-009",)

    # Holding municipal license (TEST-DOC-010) also satisfies HOSTEL_PROOF
    with_license_doc = evaluate_resolved_scheme(
        detail,
        answers,
        documents_held={"TEST-DOC-008", "TEST-DOC-010"},
        as_of=date(2026, 12, 17),
    )
    assert with_license_doc.readiness.status is ReadinessStatus.READY
    assert with_license_doc.readiness.alternative_groups[0].satisfied_by == ("TEST-DOC-010",)

    # Missing both alternative proof docs -> readiness missing, eligibility still Potential match
    missing_proof = evaluate_resolved_scheme(
        detail,
        answers,
        documents_held={"TEST-DOC-008"},
        as_of=date(2026, 12, 17),
    )
    assert missing_proof.decision is DecisionLabel.POTENTIAL_MATCH
    assert missing_proof.readiness.status is ReadinessStatus.MISSING_DOCUMENTS
    assert missing_proof.readiness.missing_alternative_groups == ("HOSTEL_PROOF",)


def test_combination_restriction_prevents_promising_overlapping_benefits() -> None:
    catalogue = load_catalogue(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    answers = {
        "expense_type": "tuition",
        "education_stage": "college",
        "state": "Gujarat",
        "annual_family_income": 200_000,
    }

    # Single scheme evaluation of TEST-004 while user already has TEST-001
    detail_004 = catalogue.resolve_scheme_detail("TEST-004")
    res_004 = evaluate_resolved_scheme(
        detail_004,
        answers,
        active_or_selected_scheme_ids={"TEST-001"},
        as_of=date(2026, 12, 17),
    )
    assert res_004.decision is DecisionLabel.POTENTIAL_MATCH
    assert res_004.has_combination_conflict is True
    assert res_004.combination_restrictions[0].incompatible_with == "TEST-001"

    # Bundle evaluation across all sample schemes detects TEST-001 <-> TEST-004 overlap
    schemes = catalogue.list_schemes()
    rules_by_scheme = {s.id: catalogue.resolve_rules(s.id) for s in schemes}
    checklists_by_scheme = {
        s.id: tuple(item.document for item in catalogue.resolve_checklists(s.id))
        for s in schemes
    }
    bundle = evaluate_scheme_bundle(
        schemes,
        rules_by_scheme,
        answers,
        checklists_by_scheme=checklists_by_scheme,
        evidence=catalogue.list_evidence(),
        sources=catalogue.list_sources(),
        combination_restrictions=(
            CombinationRestriction(
                scheme_id="TEST-004",
                incompatible_with="TEST-001",
                reason="Cannot be combined with TEST-001 in the same academic cycle.",
                evidence_ids=("TEST-EVID-004",),
                cycle="2026-2027",
            ),
        ),
        as_of=date(2026, 12, 17),
    )
    assert bundle.scheme_results["TEST-001"].decision is DecisionLabel.POTENTIAL_MATCH
    assert bundle.scheme_results["TEST-004"].decision is DecisionLabel.POTENTIAL_MATCH
    assert bundle.scheme_results["TEST-001"].has_combination_conflict is True
    assert bundle.scheme_results["TEST-004"].has_combination_conflict is True
    assert len(bundle.combination_conflicts) == 1
    assert {
        bundle.combination_conflicts[0].scheme_id,
        bundle.combination_conflicts[0].incompatible_with,
    } == {"TEST-001", "TEST-004"}


# --- 8. Results view projection, non-guarantee, and full sample catalogue run ---


def test_results_view_payload_and_sample_catalogue_counts() -> None:
    catalogue = load_catalogue(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    detail_001 = catalogue.resolve_scheme_detail("TEST-001")
    answers = {
        "expense_type": "tuition",
        "education_stage": "college",
        "state": "Gujarat",
        "annual_family_income": 200_000,
    }

    res_a = evaluate_resolved_scheme(detail_001, answers, as_of=date(2026, 12, 17))
    res_b = evaluate_resolved_scheme(detail_001, answers, as_of=date(2026, 12, 17))
    assert res_a == res_b  # pure & deterministic

    view = res_a.to_results_view()
    assert view.scheme_id == "TEST-001"
    assert view.decision is DecisionLabel.POTENTIAL_MATCH
    assert "does not guarantee approval" in view.guarantee_disclaimer.lower()
    assert view.evidence_ids == ("TEST-EVID-001",)
    assert view.rule_items[0].rule_id == "TEST-RULE-001"
    assert view.rule_items[0].decision is DecisionLabel.POTENTIAL_MATCH
    assert view.rule_items[0].evidence_ids == ("TEST-EVID-001",)
    assert [c.field for c in view.condition_items] == [
        "expense_type",
        "education_stage",
        "state",
        "annual_family_income",
    ]
    assert all(c.rule_id == "TEST-RULE-001" for c in view.condition_items)
    assert all(c.evidence_ids == ("TEST-EVID-001",) for c in view.condition_items)
    assert view.to_dict()["decision"] == "Potential match"

    # Evaluate TEST-005 (uncertain period on family_income_uncertain_clause)
    res_005 = evaluate_resolved_scheme(
        catalogue.resolve_scheme_detail("TEST-005"),
        {"state": "Puducherry", "education_stage": "college"},
        as_of=date(2026, 12, 17),
    )
    assert res_005.decision is DecisionLabel.OFFICIAL_REVIEW_NEEDED
    assert res_005.counts.passed == 2
    assert res_005.counts.failed == 0
    assert res_005.counts.unknown == 1

    # Evaluate TEST-012 (upcoming window)
    res_012 = evaluate_resolved_scheme(
        catalogue.resolve_scheme_detail("TEST-012"),
        {"sector": "health", "state": "Maharashtra", "age": 65},
        as_of=date(2026, 12, 17),
    )
    assert res_012.decision is DecisionLabel.POTENTIAL_MATCH
    assert res_012.availability.status is AvailabilityStatus.UPCOMING
    assert res_012.availability.is_available is False

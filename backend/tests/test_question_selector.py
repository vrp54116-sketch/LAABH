"""Bounded guided flows over a fee, hostel and unrelated synthetic record."""


import pytest
from fastapi.testclient import TestClient

from app.catalogue import Catalogue, ComparisonOp, Question, QuestionOption, RulePredicate
from app.guided_search import GuidedSearchEngine, LocalRetriever, SearchState
from app.guided_search.engine import _eval_predicate
from app.guided_search.selector import RANGES, Outcome, rank_questions
from app.guided_search.state import AnswerAction, EditAction, NewQueryAction, SetLocaleAction, TransitionResult
from app.main import create_app
from app.settings import Settings

FEE = "TEST-001"
HOSTEL = "TEST-002"
UNRELATED = "TEST-010"
BROAD = "Can I get help with college expenses?"
EXPENSE = "expense_type"
STATE = "TEST-Q-STATE"
STAGE = "TEST-Q-STAGE"
INCOME = "TEST-Q-INCOME"
HOUSING = "TEST-Q-HOSTEL"


class ThreeRecordRetriever:
    def __init__(self, catalogue: Catalogue) -> None:
        self.local = LocalRetriever(catalogue)

    def retrieve(self, query: str, **kwargs):
        return [
            hit for hit in self.local.retrieve(query, **kwargs)
            if hit.scheme_id in {FEE, HOSTEL, UNRELATED}
        ]


@pytest.fixture
def guide() -> GuidedSearchEngine:
    catalogue = Catalogue.load()
    return GuidedSearchEngine(catalogue, ThreeRecordRetriever(catalogue))


def start(guide: GuidedSearchEngine, query: str = BROAD) -> TransitionResult:
    return guide.apply_transition(SearchState(), NewQueryAction(type="new_query", query=query))


def answer(guide: GuidedSearchEngine, result: TransitionResult, choice: str) -> TransitionResult:
    assert result.next_question is not None
    return guide.apply_transition(result.state, AnswerAction(
        type="answer", question_id=result.next_question.question_id, option_id=choice,
    ))


def snapshot(result: TransitionResult) -> tuple[str | None, list[str]]:
    return (
        result.next_question.question_id if result.next_question else None,
        sorted(candidate.scheme_id for candidate in result.candidates),
    )


def trace(
    label: str, guide: GuidedSearchEngine, query: str, choices: list[str],
    expected: list[tuple[str | None, list[str]]],
) -> None:
    result = start(guide, query)
    steps = [snapshot(result)]
    for choice in choices:
        result = answer(guide, result, choice)
        steps.append(snapshot(result))
    assert steps == expected
    assert result.next_question is None
    print(label + " " + " | ".join(
        f"{choice} → {question or 'results'} [{','.join(ids)}]"
        for choice, (question, ids) in zip(["query", *choices], steps, strict=True)
    ))


def test_expense_path_trace(guide: GuidedSearchEngine) -> None:
    trace("ambiguous", guide, BROAD, ["living", "Gujarat", "public_hostel"], [
        (EXPENSE, [FEE, HOSTEL]), (STATE, [HOSTEL]), (HOUSING, [HOSTEL]), (None, [HOSTEL]),
    ])
    trace("specific", guide, "Tuition reimbursement", ["Gujarat", "college", "300000"], [
        (STATE, [FEE]), (STAGE, [FEE]), (INCOME, [FEE]), (None, [FEE]),
    ])
    trace("conflict", guide, "Hostel fees", ["Gujarat", "home"], [
        (STATE, [HOSTEL]), (HOUSING, [HOSTEL]), (None, []),
    ])
    trace("skip all", guide, "Fees for college", ["unsure"] * 4, [
        (EXPENSE, [FEE, HOSTEL]), (STATE, [FEE, HOSTEL]), (STAGE, [FEE, HOSTEL]),
        (INCOME, [FEE, HOSTEL]), (None, [FEE, HOSTEL]),
    ])
    trace("view now", guide, BROAD, ["unsure", "view_results"], [
        (EXPENSE, [FEE, HOSTEL]), (STATE, [FEE, HOSTEL]), (None, [FEE, HOSTEL]),
    ])
    trace("both", guide, BROAD, ["both", "view_results"], [
        (EXPENSE, [FEE, HOSTEL]), (STATE, [FEE, HOSTEL]), (None, [FEE, HOSTEL]),
    ])
    trace("tuition", guide, BROAD, ["tuition", "view_results"], [
        (EXPENSE, [FEE, HOSTEL]), (STATE, [FEE]), (None, [FEE]),
    ])


@pytest.mark.parametrize("query", [
    "कॉलेज की फीस में मदद", "College ka kharch kaise bharu?", "Help with expenses while I study",
])
def test_expense_wording_and_ids_are_localized(guide: GuidedSearchEngine, query: str) -> None:
    english = start(guide, query)
    hindi = guide.apply_transition(english.state, SetLocaleAction(type="set_locale", locale="hi"))
    assert english.next_question and hindi.next_question
    assert snapshot(english) == snapshot(hindi) == (EXPENSE, [FEE, HOSTEL])
    ids = ["tuition", "living", "both", "unsure", "view_results"]
    assert [o.id for o in english.next_question.options] == [o.id for o in hindi.next_question.options] == ids
    assert english.next_question.label != hindi.next_question.label
    assert english.next_question.why != hindi.next_question.why


def test_conflicting_option_id_leaves_current_question_and_results(guide: GuidedSearchEngine) -> None:
    initial = start(guide)
    bad = answer(guide, initial, "Gujarat")
    assert bad.state == initial.state
    assert bad.resolution.status == "unmatched"
    assert snapshot(bad) == (EXPENSE, [FEE, HOSTEL])
    assert snapshot(answer(guide, bad, "view_results")) == (None, [FEE, HOSTEL])


def test_edit_to_unsure_reopens_both_expense_groups(guide: GuidedSearchEngine) -> None:
    specific = start(guide, "Tuition reimbursement")
    edit = guide.apply_transition(specific.state, EditAction(type="edit", field=EXPENSE))
    skipped = answer(guide, edit, "unsure")
    assert snapshot(skipped) == (STATE, [FEE, HOSTEL])
    results = guide.apply_transition(skipped.state, AnswerAction(
        type="answer", question_id=STATE, text="Show results now",
    ))
    assert snapshot(results) == (None, [FEE, HOSTEL])


def test_bracket_that_straddles_the_threshold_remains_unresolved() -> None:
    predicate = RulePredicate("annual_family_income", ComparisonOp.LTE, 275_000, "INR", "year", INCOME)
    assert _eval_predicate(predicate, {"annual_family_income": "250000"})[0] is True
    assert _eval_predicate(predicate, {"annual_family_income": "300000"})[0] is None
    assert _eval_predicate(predicate, {"annual_family_income": "over_350000"})[0] is False


def test_simulation_prefers_checklist_impact_then_sensitivity_then_choice_count() -> None:
    def question(field: str, count: int) -> Question:
        ids = list(RANGES[field]) if field in RANGES else [str(i) for i in range(count)]
        return Question(field, field, {}, tuple(QuestionOption(key, {}) for key in ids[:count]), {})

    baseline = {FEE: Outcome((None,), (("proof", None),))}
    options = [question("annual_family_income", 3), question("age", 2),
               question("education_stage", 3), question("sector", 2), question("state", 2),
               question("irrelevant", 2)]

    def simulate(field: str, _: str) -> dict[str, Outcome]:
        if field == "irrelevant":
            return baseline
        if field == "state":
            return {FEE: Outcome((None,), (("proof", True),))}
        return {FEE: Outcome((True,), (("proof", None),))}

    assert [q.field for q in rank_questions(options, baseline, simulate)] == [
        "state", "sector", "education_stage", "age", "annual_family_income",
    ]


def test_transition_route_returns_results_on_request() -> None:
    app = create_app(settings_loader=lambda: Settings())
    with TestClient(app) as client:
        response = client.post("/api/search/transition", json={
            "action": {"type": "new_query", "query": "College costs"},
        })
        assert response.status_code == 200
        reply = response.json()
        assert reply["next_question"]["question_id"] == EXPENSE
        immediate = client.post("/api/search/transition", json={
            "state": reply["state"],
            "action": {"type": "answer", "question_id": EXPENSE, "option_id": "view_results"},
        })
        assert immediate.status_code == 200
        final = immediate.json()
        assert final["next_question"] is None
        assert final["state"]["show_results"]
        assert {FEE, HOSTEL} <= {candidate["scheme_id"] for candidate in final["candidates"]}
        assert UNRELATED not in {candidate["scheme_id"] for candidate in final["candidates"]}

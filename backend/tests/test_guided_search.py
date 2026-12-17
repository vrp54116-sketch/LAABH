from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.catalogue import Catalogue, CatalogueMode
from app.guided_search import (
    ExpenseIntent,
    GuidedSearchEngine,
    SearchState,
    parse_expense_intent,
)
from app.guided_search.state import (
    AnswerAction,
    ClearAction,
    EditAction,
    NewQueryAction,
    RestartAction,
    SetLocaleAction,
    SkipAction,
)
from app.main import create_app
from app.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def sample_engine() -> GuidedSearchEngine:
    catalogue = Catalogue.load(CatalogueMode.SAMPLE, project_root=REPO_ROOT)
    return GuidedSearchEngine(catalogue)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


# ---------------------------------------------------------------------------
# Part 1: Expense-intent parser & semantic retrieval (English, Hindi, Hinglish, mixed-script)
# ---------------------------------------------------------------------------


def test_broad_college_fees_triggers_expense_question(sample_engine: GuidedSearchEngine) -> None:
    queries = [
        "Mujhe college ki fees bharne mein dikkat ho rahi hai.",
        "मुझे कॉलेज की फीस भरने में दिक्कत हो रही है।",
        "मुझे college की fees भरने में problem हो रही है",
        "I am having trouble paying my college fees.",
    ]
    for query in queries:
        parsed = parse_expense_intent(query)
        assert parsed.intent is ExpenseIntent.AMBIGUOUS, query
        assert parsed.explicit is False, query
        assert parsed.should_skip_expense_question is False, query

        res = sample_engine.apply_transition(
            SearchState(), NewQueryAction(type="new_query", query=query)
        )
        assert res.next_question is not None, query
        assert res.next_question.field == "expense_type", query
        assert res.next_question.question_id in ("TEST-Q-EXPENSE", "expense_type"), query
        assert "expense_type" not in res.state.confirmed_answers
        assert "TEST-Q-EXPENSE" not in res.state.skipped_questions
        assert "expense_type" not in res.state.skipped_questions
        # Semantic retrieval keeps education candidates and excludes unrelated sectors
        cand_ids = {c.scheme_id for c in res.candidates}
        assert "TEST-001" in cand_ids
        assert "TEST-010" not in cand_ids
        assert "TEST-011" not in cand_ids


def test_sirf_tuition_fees_skips_expense_question(sample_engine: GuidedSearchEngine) -> None:
    queries = [
        "Sirf tuition fees",
        "सिर्फ ट्यूशन फीस",
        "केवल ट्यूशन शुल्क",
        "सिर्फ tuition fees",
        "only tuition fees",
    ]
    for query in queries:
        parsed = parse_expense_intent(query)
        assert parsed.intent is ExpenseIntent.TUITION, query
        assert parsed.explicit is True, query
        assert parsed.should_skip_expense_question is True, query

        res = sample_engine.apply_transition(
            SearchState(), NewQueryAction(type="new_query", query=query)
        )
        assert res.state.inferred_suggestions["expense_type"].value == "tuition"
        assert res.state.inferred_suggestions["expense_type"].explicit is True
        assert res.next_question is None or res.next_question.question_id != "TEST-Q-EXPENSE"
        # Hostel-only and combined-only schemes are excluded
        cand_ids = {c.scheme_id for c in res.candidates}
        assert "TEST-001" in cand_ids
        assert "TEST-002" not in cand_ids
        assert "TEST-007" not in cand_ids


def test_dono_means_both_only_in_expense_question_context(
    sample_engine: GuidedSearchEngine,
) -> None:
    for word in ("Dono", "दोनों", "both"):
        # Outside expense_type context: must NOT mean combined
        standalone = parse_expense_intent(word, question_context=None)
        assert standalone.intent is ExpenseIntent.AMBIGUOUS
        assert standalone.explicit is False
        assert standalone.contextual_both_rejected is True

        wrong_context = parse_expense_intent(word, question_context="accommodation_type")
        assert wrong_context.intent is ExpenseIntent.AMBIGUOUS
        assert wrong_context.explicit is False

        # Inside expense_type context: resolves to combined
        right_context = parse_expense_intent(word, question_context="expense_type")
        assert right_context.intent is ExpenseIntent.COMBINED
        assert right_context.explicit is True

    # End-to-end transition: answering TEST-Q-EXPENSE with "Dono" vs TEST-Q-HOSTEL with "Dono"
    s0 = sample_engine.apply_transition(
        SearchState(),
        NewQueryAction(type="new_query", query="Mujhe college ki fees bharne mein dikkat ho rahi hai."),
    )
    assert s0.next_question is not None
    assert s0.next_question.field == "expense_type"

    # Answer TEST-Q-EXPENSE with plain text "Dono" -> confirmed_answers["expense_type"] == "both" (or "combined")
    s1 = sample_engine.apply_transition(
        s0.state,
        AnswerAction(type="answer", question_id=s0.next_question.question_id, text="Dono"),
    )
    assert s1.resolution.status == "ok"
    assert s1.state.confirmed_answers["expense_type"] in ("combined", "both")

    # Advance through guided questions until TEST-Q-HOSTEL is reached, then try "Dono"
    s_cur = sample_engine.apply_transition(
        s1.state,
        AnswerAction(type="answer", question_id="TEST-Q-STATE", option_id="Gujarat"),
    )
    s_cur = sample_engine.apply_transition(
        s_cur.state,
        AnswerAction(type="answer", question_id="TEST-Q-STAGE", option_id="college"),
    )
    if s_cur.next_question is not None and s_cur.next_question.question_id != "TEST-Q-HOSTEL":
        s_cur = sample_engine.apply_transition(
            s_cur.state,
            AnswerAction(
                type="answer",
                question_id=s_cur.next_question.question_id,
                option_id=s_cur.next_question.options[0].id,
            ),
        )
    assert s_cur.next_question is not None
    assert s_cur.next_question.question_id == "TEST-Q-HOSTEL"
    s_bad = sample_engine.apply_transition(
        s_cur.state,
        AnswerAction(type="answer", question_id="TEST-Q-HOSTEL", text="Dono"),
    )
    assert s_bad.resolution.status == "ambiguous"
    assert "accommodation_type" not in s_bad.state.confirmed_answers
    assert len(s_bad.resolution.supported_options) >= 3


def test_hostel_nahi_bas_fees_avoids_hostel_path(sample_engine: GuidedSearchEngine) -> None:
    queries = [
        "Hostel nahi, bas fees",
        "हॉस्टल नहीं, बस फीस",
        "Hostel नहीं, bas fees",
        "No hostel, only tuition fees",
    ]
    for query in queries:
        parsed = parse_expense_intent(query)
        assert parsed.intent is ExpenseIntent.TUITION, query
        assert parsed.avoid_hostel is True, query
        assert parsed.should_skip_expense_question is True, query

        res = sample_engine.apply_transition(
            SearchState(), NewQueryAction(type="new_query", query=query)
        )
        assert res.state.inferred_suggestions["expense_type"].value == "tuition"
        assert "accommodation_type" not in res.state.inferred_suggestions
        assert res.next_question is None or res.next_question.question_id != "TEST-Q-HOSTEL"
        assert all(q.question_id != "TEST-Q-HOSTEL" for q in res.active_questions)
        cand_ids = {c.scheme_id for c in res.candidates}
        assert "TEST-002" not in cand_ids
        assert "TEST-007" not in cand_ids
        assert "TEST-003" not in cand_ids
        assert not any(doc.is_hostel_specific for doc in res.active_document_requirements)


def test_pg_ka_rent_aur_tuition_keeps_both_needs(sample_engine: GuidedSearchEngine) -> None:
    queries = [
        "PG ka rent aur tuition",
        "पीजी का किराया और ट्यूशन",
        "PG का rent और tuition",
        "PG rent and tuition fees",
    ]
    for query in queries:
        parsed = parse_expense_intent(query)
        assert parsed.intent is ExpenseIntent.COMBINED, query
        assert parsed.needs == ("tuition", "accommodation"), query
        assert parsed.should_skip_expense_question is True, query

        res = sample_engine.apply_transition(
            SearchState(), NewQueryAction(type="new_query", query=query)
        )
        assert res.state.inferred_suggestions["expense_type"].value == "combined"
        assert res.next_question is None or res.next_question.question_id != "TEST-Q-EXPENSE"
        cand_ids = {c.scheme_id for c in res.candidates}
        # Keeps combined (TEST-003, TEST-004, TEST-008) and both individual needs (TEST-001, TEST-007)
        assert "TEST-003" in cand_ids
        assert "TEST-001" in cand_ids
        assert "TEST-007" in cand_ids


def test_living_costs_and_unsure_phrases() -> None:
    living = parse_expense_intent("केवल छात्रावास का किराया")
    assert living.intent is ExpenseIntent.ACCOMMODATION
    assert living.explicit is True

    living_en = parse_expense_intent("living costs only")
    assert living_en.intent is ExpenseIntent.ACCOMMODATION
    assert living_en.explicit is True

    unsure = parse_expense_intent("पता नहीं", question_context="expense_type")
    assert unsure.intent is ExpenseIntent.UNSURE
    assert unsure.explicit is True


# ---------------------------------------------------------------------------
# Part 2: Preserve confirmed answers & deterministic transitions
# ---------------------------------------------------------------------------


def test_switching_both_costs_to_tuition_removes_hostel_docs_and_preserves_domicile(
    sample_engine: GuidedSearchEngine,
) -> None:
    # Start broad query -> answer expense=combined -> state=Gujarat -> stage=college -> hostel=private_hostel
    r1 = sample_engine.apply_transition(
        SearchState(),
        NewQueryAction(type="new_query", query="Mujhe college ki fees bharne mein dikkat ho rahi hai."),
    )
    r2 = sample_engine.apply_transition(
        r1.state,
        AnswerAction(type="answer", question_id="TEST-Q-EXPENSE", option_id="combined"),
    )
    r3 = sample_engine.apply_transition(
        r2.state,
        AnswerAction(type="answer", question_id="TEST-Q-STATE", option_id="Gujarat"),
    )
    r4 = sample_engine.apply_transition(
        r3.state,
        AnswerAction(type="answer", question_id="TEST-Q-STAGE", option_id="college"),
    )
    r5 = sample_engine.apply_transition(
        r4.state,
        AnswerAction(type="answer", question_id="TEST-Q-HOSTEL", option_id="private_hostel"),
    )

    assert r5.state.confirmed_answers == {
        "expense_type": "both",
        "state": "Gujarat",
        "education_stage": "college",
        "accommodation_type": "private_hostel",
    }
    doc_ids_both = {d.document_id for d in r5.active_document_requirements}
    # Hostel-specific documents (combined hostel cert + conditional private hostel rent/license) are present
    assert "TEST-DOC-004" in doc_ids_both
    assert "TEST-DOC-009" in doc_ids_both
    assert "TEST-DOC-010" in doc_ids_both

    # Now switch expense_type from combined (both costs) -> tuition only
    r6 = sample_engine.apply_transition(
        r5.state,
        EditAction(type="edit", field="expense_type", value="tuition"),
    )
    # Dependent accommodation_type is invalidated; independent domicile & stage are preserved!
    assert "accommodation_type" not in r6.state.confirmed_answers
    assert r6.state.confirmed_answers["expense_type"] == "tuition"
    assert r6.state.confirmed_answers["state"] == "Gujarat"
    assert r6.state.confirmed_answers["education_stage"] == "college"
    assert "accommodation_type" in r6.resolution.invalidated_fields

    # Hostel-specific document requirements are completely removed!
    doc_ids_tuition = {d.document_id for d in r6.active_document_requirements}
    assert "TEST-DOC-003" not in doc_ids_tuition
    assert "TEST-DOC-004" not in doc_ids_tuition
    assert "TEST-DOC-009" not in doc_ids_tuition
    assert "TEST-DOC-010" not in doc_ids_tuition
    assert not any(d.is_hostel_specific for d in r6.active_document_requirements)
    assert "TEST-DOC-001" in doc_ids_tuition
    assert "TEST-DOC-005" in doc_ids_tuition


def test_changing_ui_language_keeps_all_answers(sample_engine: GuidedSearchEngine) -> None:
    r1 = sample_engine.apply_transition(
        SearchState(locale="en"),
        NewQueryAction(type="new_query", query="Mujhe college ki fees bharne mein dikkat ho rahi hai."),
    )
    r2 = sample_engine.apply_transition(
        r1.state,
        AnswerAction(type="answer", question_id="TEST-Q-EXPENSE", option_id="tuition"),
    )
    r3 = sample_engine.apply_transition(
        r2.state,
        SkipAction(type="skip", question_id="TEST-Q-STATE"),
    )
    rev_before = r3.state.revision

    r_hi = sample_engine.apply_transition(
        r3.state,
        SetLocaleAction(type="set_locale", locale="hi"),
    )
    assert r_hi.state.locale == "hi"
    assert r_hi.state.confirmed_answers == {"expense_type": "tuition"}
    assert r_hi.state.skipped_questions == ["TEST-Q-STATE"]
    assert r_hi.state.original_query == r3.state.original_query
    assert r_hi.state.revision == rev_before + 1
    assert r_hi.next_question is not None
    assert r_hi.next_question.label == r_hi.next_question.labels["hi"]

    r_hinglish = sample_engine.apply_transition(
        r_hi.state,
        SetLocaleAction(type="set_locale", locale="hi-Latn"),
    )
    assert r_hinglish.state.locale == "hi-Latn"
    assert r_hinglish.state.confirmed_answers == {"expense_type": "tuition"}
    assert r_hinglish.next_question is not None
    assert r_hinglish.next_question.label == r_hinglish.next_question.labels["hi-Latn"]


def test_backtracking_repeated_clicks_skip_clear_and_restart(
    sample_engine: GuidedSearchEngine,
) -> None:
    r1 = sample_engine.apply_transition(
        SearchState(),
        NewQueryAction(type="new_query", query="Sirf tuition fees"),
    )
    # Skipping a question moves to the next question; repeated skip is an idempotent no-op
    assert r1.next_question is not None
    first_qid = r1.next_question.question_id
    r_skip1 = sample_engine.apply_transition(
        r1.state, SkipAction(type="skip", question_id=first_qid)
    )
    assert first_qid in r_skip1.state.skipped_questions
    rev_after_skip = r_skip1.state.revision

    r_skip2 = sample_engine.apply_transition(
        r_skip1.state, SkipAction(type="skip", question_id=first_qid)
    )
    assert r_skip2.resolution.status == "no_op"
    assert r_skip2.state.skipped_questions == [first_qid]
    assert r_skip2.state.revision == rev_after_skip

    # Answer next question, repeat click on same option -> no_op
    q2 = r_skip1.next_question
    assert q2 is not None
    opt_id = q2.options[0].id
    r_ans1 = sample_engine.apply_transition(
        r_skip1.state,
        AnswerAction(type="answer", question_id=q2.question_id, option_id=opt_id),
    )
    r_ans2 = sample_engine.apply_transition(
        r_ans1.state,
        AnswerAction(type="answer", question_id=q2.question_id, option_id=opt_id),
    )
    assert r_ans2.resolution.status == "no_op"
    assert r_ans2.state.revision == r_ans1.state.revision

    # Backtracking: reopen expense_type for editing while keeping other confirmed answers
    r_backtrack = sample_engine.apply_transition(
        r_ans1.state,
        EditAction(type="edit", field="expense_type"),
    )
    assert r_backtrack.state.editing_question_id == "TEST-Q-EXPENSE"
    assert r_backtrack.next_question is not None
    assert r_backtrack.next_question.field == "expense_type"
    assert r_backtrack.state.confirmed_answers[q2.field] == opt_id

    # Clear explicit inferred expense_type -> expense_type question becomes active again
    r_clear = sample_engine.apply_transition(
        r_ans1.state,
        ClearAction(type="clear", field="expense_type"),
    )
    assert "expense_type" in r_clear.state.cleared_fields
    assert r_clear.next_question is not None
    assert r_clear.next_question.field == "expense_type"

    # Restart clears state while preserving locale and incrementing revision monotonically
    r_restart = sample_engine.apply_transition(
        r_clear.state,
        RestartAction(type="restart"),
    )
    assert r_restart.state.original_query == ""
    assert r_restart.state.confirmed_answers == {}
    assert r_restart.state.skipped_questions == []
    assert r_restart.state.revision == r_clear.state.revision + 1


def test_ambiguous_reply_shows_options_and_short_reply_never_auto_researches(
    sample_engine: GuidedSearchEngine,
) -> None:
    r1 = sample_engine.apply_transition(
        SearchState(),
        NewQueryAction(type="new_query", query="PG ka rent aur tuition"),
    )
    r2 = sample_engine.apply_transition(
        r1.state,
        AnswerAction(type="answer", question_id="TEST-Q-STATE", option_id="Gujarat"),
    )
    r3 = sample_engine.apply_transition(
        r2.state,
        AnswerAction(type="answer", question_id="TEST-Q-STAGE", option_id="college"),
    )
    if r3.next_question is not None and r3.next_question.question_id != "TEST-Q-HOSTEL":
        r3 = sample_engine.apply_transition(
            r3.state,
            AnswerAction(
                type="answer",
                question_id=r3.next_question.question_id,
                option_id=r3.next_question.options[0].id,
            ),
        )
    assert r3.next_question is not None
    assert r3.next_question.question_id == "TEST-Q-HOSTEL"

    # Typing "hostel" has two plausible meanings (public_hostel vs private_hostel)
    r_ambig = sample_engine.apply_transition(
        r3.state,
        AnswerAction(type="answer", question_id="TEST-Q-HOSTEL", text="hostel"),
    )
    assert r_ambig.resolution.status == "ambiguous"
    assert set(r_ambig.resolution.matching_option_ids) == {
        "public_hostel",
        "private_hostel",
    }
    assert len(r_ambig.resolution.supported_options) >= 3
    assert "accommodation_type" not in r_ambig.state.confirmed_answers

    # Typing an unrelated short reply does NOT trigger a new search without confirmation
    r_short = sample_engine.apply_transition(
        r3.state,
        AnswerAction(type="answer", question_id="TEST-Q-HOSTEL", text="drip irrigation"),
    )
    assert r_short.resolution.status == "unmatched"
    assert r_short.resolution.pending_new_query_confirmation == "drip irrigation"
    assert r_short.state.original_query == "PG ka rent aur tuition"
    assert r_short.state.confirmed_answers["state"] == "Gujarat"
    assert r_short.state.confirmed_answers["education_stage"] == "college"


def test_fastapi_search_transition_and_meta_routes() -> None:
    with TestClient(create_app(settings_loader=Settings, project_root=REPO_ROOT)) as client:
        meta_resp = client.get("/api/search/meta")
        assert meta_resp.status_code == 200
        meta = meta_resp.json()
        assert meta["mode"] == "sample"
        assert meta["scheme_count"] == 12
        assert meta["supported_locales"] == ["en", "hi", "hi-Latn"]

        trans_resp = client.post(
            "/api/search/transition",
            json={
                "state": SearchState().model_dump(),
                "action": {
                    "type": "new_query",
                    "query": "Mujhe college ki fees bharne mein dikkat ho rahi hai.",
                },
                "request_id": "req-1",
            },
        )
        assert trans_resp.status_code == 200
        payload = trans_resp.json()
        assert payload["revision"] == 1
        assert payload["request_id"] == "req-1"
        assert payload["next_question"]["field"] == "expense_type"

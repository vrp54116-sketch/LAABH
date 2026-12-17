import assert from "node:assert/strict";
import test from "node:test";

import {
  SearchSessionController,
  createInitialSearchState,
  isShortReplyInActiveSession,
  type SearchAction,
  type SearchState,
  type TransitionResult,
} from "../lib/searchState.ts";

function fakeResult(
  state: SearchState,
  requestId: string,
  overrides: Partial<TransitionResult> = {},
): TransitionResult {
  return {
    state,
    candidates: [],
    excluded_count: 0,
    active_document_requirements: [],
    next_question: {
      question_id: "TEST-Q-STATE",
      field: "state",
      label: "Which state?",
      why: "Jurisdiction filter",
      labels: { en: "Which state?" },
      why_map: { en: "Jurisdiction filter" },
      options: [{ id: "Gujarat", label: "Gujarat", labels: { en: "Gujarat" } }],
      suggested_option_id: null,
      current_value: null,
    },
    active_questions: [],
    resolution: {
      status: "ok",
      message: "Updated",
      supported_options: [],
      matching_option_ids: [],
      pending_new_query_confirmation: null,
      invalidated_fields: [],
    },
    revision: state.revision,
    request_id: requestId,
    ...overrides,
  };
}

test("ignores stale out-of-order network responses using request seq and revision IDs", async () => {
  let resolveFirst!: (val: TransitionResult) => void;
  let resolveSecond!: (val: TransitionResult) => void;
  let callIndex = 0;

  const controller = new SearchSessionController(async ({ state, action, request_id }) => {
    callIndex += 1;
    if (callIndex === 1) {
      return new Promise<TransitionResult>((res) => {
        resolveFirst = res;
      });
    }
    return new Promise<TransitionResult>((res) => {
      resolveSecond = res;
    });
  });

  // Fire request 1 (combined) and then immediately request 2 (tuition) before request 1 finishes
  const p1 = controller.dispatch({
    type: "answer",
    question_id: "TEST-Q-EXPENSE",
    option_id: "combined",
  });
  const p2 = controller.dispatch({
    type: "answer",
    question_id: "TEST-Q-EXPENSE",
    option_id: "tuition",
  });

  // Network returns request 2 FIRST (revision 2)
  const state2: SearchState = {
    ...createInitialSearchState(),
    original_query: "college fees",
    confirmed_answers: { expense_type: "tuition" },
    revision: 2,
  };
  resolveSecond(fakeResult(state2, "req-2"));
  const outcome2 = await p2;
  assert.equal(outcome2.applied, true);
  assert.equal(outcome2.ignoredAsStale, false);
  assert.equal(controller.getState().confirmed_answers.expense_type, "tuition");
  assert.equal(controller.getState().revision, 2);

  // Network returns request 1 LATER (stale revision 1) -> MUST be ignored!
  const state1: SearchState = {
    ...createInitialSearchState(),
    original_query: "college fees",
    confirmed_answers: { expense_type: "combined" },
    revision: 1,
  };
  resolveFirst(fakeResult(state1, "req-1"));
  const outcome1 = await p1;
  assert.equal(outcome1.applied, false);
  assert.equal(outcome1.ignoredAsStale, true);
  assert.equal(controller.getState().confirmed_answers.expense_type, "tuition");
  assert.equal(controller.getState().revision, 2);
});

test("coalesces repeated identical clicks and blocks duplicate skip", async () => {
  let calls = 0;
  let release!: (val: TransitionResult) => void;

  const controller = new SearchSessionController(async () => {
    calls += 1;
    return new Promise<TransitionResult>((res) => {
      release = res;
    });
  });

  const action: SearchAction = { type: "skip", question_id: "TEST-Q-EXPENSE" };
  const p1 = controller.dispatch(action);
  const p2 = controller.dispatch(action);

  assert.equal(calls, 1);

  const skippedState: SearchState = {
    ...createInitialSearchState(),
    skipped_questions: ["TEST-Q-EXPENSE"],
    revision: 1,
  };
  release(fakeResult(skippedState, "req-1"));
  const [o1, o2] = await Promise.all([p1, p2]);
  assert.equal(o1.applied, true);
  assert.equal(o2.applied, true);

  // A third click to skip the same already-skipped question is coalesced client-side
  const o3 = await controller.dispatch(action);
  assert.equal(calls, 1);
  assert.equal(o3.coalescedDuplicate, true);
  assert.deepEqual(controller.getState().skipped_questions, ["TEST-Q-EXPENSE"]);
});

test("preserves answers and skipped questions on locale change and guards short replies", async () => {
  const controller = new SearchSessionController(async ({ state, action, request_id }) => {
    if (action.type === "new_query") {
      return fakeResult(
        {
          ...state,
          original_query: action.query,
          confirmed_answers: { state: "Gujarat" },
          skipped_questions: ["TEST-Q-AGE"],
          revision: state.revision + 1,
        },
        request_id,
      );
    }
    if (action.type === "set_locale") {
      return fakeResult(
        {
          ...state,
          locale: action.locale,
          revision: state.revision + 1,
        },
        request_id,
      );
    }
    return fakeResult(state, request_id);
  });

  await controller.dispatch({
    type: "new_query",
    query: "Mujhe college ki fees bharne mein dikkat ho rahi hai.",
  });

  assert.equal(
    isShortReplyInActiveSession(controller.getState(), "Dono", true),
    true,
  );
  assert.equal(
    isShortReplyInActiveSession(
      controller.getState(),
      "I want to search for agriculture drip irrigation subsidy in Gujarat",
      true,
    ),
    false,
  );

  await controller.dispatch({ type: "set_locale", locale: "hi" });
  assert.equal(controller.getState().locale, "hi");
  assert.equal(controller.getState().confirmed_answers.state, "Gujarat");
  assert.deepEqual(controller.getState().skipped_questions, ["TEST-Q-AGE"]);
});

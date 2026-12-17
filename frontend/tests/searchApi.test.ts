import assert from "node:assert/strict";
import test from "node:test";
import { SearchRequests, type SearchResponse, type SearchSnapshot } from "../lib/searchApi.ts";
import { prepareSearch } from "../lib/searchPrivacy.ts";

const snapshot: SearchSnapshot = {
  query: "college fees", locale: "en", answers: {}, skipped_fields: [], show_results: false,
};

test("a slow first search cannot replace the newer visible answer", async () => {
  const releases = new Map<number, (response: SearchResponse) => void>();
  const requests = new SearchRequests((request) => new Promise((resolve) => {
    // Model a response that arrives even after the browser has cancelled it.
    releases.set(request.revision, resolve);
  }));
  let visible: SearchResponse | undefined;
  const callbacks = {
    start: () => {},
    success: (response: SearchResponse) => { visible = response; },
    failure: () => assert.fail("Search failed unexpectedly"),
  };
  function reply(revision: number, count: number): SearchResponse {
    return {
      data_mode: "sample", search_mode: "local", revision, action: "results",
      question: null, candidate_count: count, results: [], warnings: [],
    };
  }

  const first = requests.run(snapshot, callbacks);
  await requests.run(snapshot, callbacks); // Double click.
  await requests.run({ ...snapshot, query: "  " }, callbacks);
  assert.equal(releases.size, 1);
  const second = requests.run({ ...snapshot, query: "hostel rent" }, callbacks);
  const latest = reply(2, 4);
  releases.get(2)!(latest);
  await second;
  assert.equal(visible, latest);
  releases.get(1)!(reply(1, 6));
  await first;
  assert.equal(visible, latest);
});

test("likely identifiers are removed without losing the search phrase", () => {
  assert.deepEqual(prepareSearch("College fees\n  for class 12"), {
    phrase: "College fees for class 12", hasSensitiveDetails: false,
  });
  for (const identifier of ["१२३४ ५६७८ ९०१२", "account no: 123456789", "abcde1234f",
                            "+91 (999) 999-9999", "student@example.invalid", "ABCD0123456"]) {
    assert.deepEqual(prepareSearch(`College fees ${identifier}`), {
      phrase: "College fees", hasSensitiveDetails: true,
    });
  }
});

test("browser uses a same-origin POST and sends profile answers in the body", async (t) => {
  const { searchApi } = await import("../lib/searchApi.ts");
  t.mock.method(globalThis, "fetch", async (url: RequestInfo | URL, options?: RequestInit) => {
    assert.equal(url, "/api/schemes/TEST-001/evaluation");
    assert.ok(options);
    assert.equal(options.credentials, "omit");
    assert.equal(options.redirect, "error");
    assert.equal(options.cache, "no-store");
    assert.equal(options.method, "POST");
    assert.ok(typeof options.body === "string");
    assert.deepEqual(JSON.parse(String(options.body)), { answers: { expense_type: "tuition" } });
    return Response.json({});
  });
  await searchApi.schemeEvaluation("TEST-001", { expense_type: "tuition" }, new AbortController().signal);
});

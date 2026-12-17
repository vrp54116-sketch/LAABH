import assert from "node:assert/strict";
import test from "node:test";
import { datasetKey, officialLink, rememberSearch } from "../lib/sessionHistory.ts";

test("recent search snapshots retain only resumable state and replace an older snapshot", () => {
  const snapshot = {
    query: "college fees", locale: "en" as const, answers: { expense_type: "tuition" },
    skipped_fields: ["state"], show_results: true, edit_field: "state",
    catalogue_fingerprint: "dataset", typed_reply: "synthetic raw reply",
  };
  const recent = rememberSearch([], snapshot);
  assert.deepEqual(recent, [{
    query: snapshot.query, answers: snapshot.answers,
    skipped_fields: snapshot.skipped_fields, show_results: true,
  }]);
  assert.equal(rememberSearch(recent, { ...snapshot, skipped_fields: [] }).length, 1);
});

test("catalogue identity scopes even an overlapping sample and real scheme ID", () => {
  const modes = { catalogue_fingerprint: "same", search_mode: "local" as const };
  assert.notEqual(datasetKey({ ...modes, data_mode: "sample" }), datasetKey({ ...modes, data_mode: "real" }));
  assert.equal(datasetKey({ ...modes, data_mode: "real", catalogue_fingerprint: null }), null);
});

test("clickable destinations require HTTPS and an Indian government hostname", () => {
  assert.equal(officialLink("https://www.education.gov.in/schemes"), "https://www.education.gov.in/schemes");
  assert.equal(officialLink("https://service.nic.in/apply"), "https://service.nic.in/apply");
  for (const value of [
    "http://education.gov.in", "https://education.gov.in.invalid", "https://education.gov.in@evil.invalid",
    "https://account:secret@education.gov.in", "https://education.gov.in:8443", "javascript:alert(1)",
    "https://127.0.0.1", "https://evil.invalid/education.gov.in",
  ]) assert.equal(officialLink(value), null);
});

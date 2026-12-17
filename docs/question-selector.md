# Guided question selector

The guided page and the indexed search API use the same selector. Each response
carries one question, its localized wording, a reason to ask it, and stable
option IDs. The question bank supplies the substantive wording. Fixed controls
support English, Hindi, and Hinglish. Selection, answer handling, and reply
formatting run locally and deterministically.

## Expense clarification

The keyword parser recognizes tuition and living-cost terms, including hostel
fees, as well as general expense language in an education query. A broad
expense query with distinct tuition and living options starts with
`expense_type`. The answer IDs are `tuition`, `living`, `both`, and `unsure`.
The existing runtime fixture IDs still resolve through the catalogue.
When a broad query misses a dedicated fee or hostel group in the local keyword
index, catalogue expense tags supply that group before scoring questions.
`both` allows schemes serving either need. A scheme whose recorded rule
requires both needs still requires that choice. `unsure` skips the field and
leaves both groups available. `view_results` returns the current shortlist and
checklists immediately.

## Follow-up scoring

1. Start with the surviving candidates and their unresolved eligibility rules
   and checklist triggers. Remove confirmed, skipped, and inapplicable
   fields. For example, a hostel-type question requires a living-cost need.
2. Evaluate each supported substantive option against the same candidate pool.
   For each option, count the candidates removed or whose checklist changes.
   Count each affected candidate once. Also count candidates whose recorded
   rule or checklist decision changes from unknown to true or false.
3. Average each count over the supported options. Prefer the higher average
   shortlist or checklist impact, then the higher average decision count.
   Ties favor the lower-sensitivity field, then fewer choices, then the stable
   question ID. An average decision count of zero means the question is omitted.
4. Use the full bounds of an age or income bracket. When a threshold falls
   inside a bracket, retain the unresolved outcome. The supported bounds are
   defined alongside their choice IDs in the selector. Unknown numeric choice
   IDs are omitted until their ranges are defined.

A skip is neither an eligibility answer nor a rejection. If every question
is skipped, the surviving candidates and unresolved conditions remain available.
Each completed question removes a field from automatic selection, so the flow
ends when no useful field remains or the user requests results.

## Three-record trace

`TEST-001` is a fee scheme, `TEST-002` is a hostel scheme, and `TEST-010`
is an unrelated irrigation record. The latter never appeared in these flows.

| Path | Choice → next question or results [remaining IDs] |
| --- | --- |
| Ambiguous | Query → `expense_type` [001, 002] → living → `TEST-Q-STATE` [002] → Gujarat → `TEST-Q-HOSTEL` [002] → public hostel → results [002] |
| Specific | Query → `TEST-Q-STATE` [001] → Gujarat → `TEST-Q-STAGE` [001] → college → `TEST-Q-INCOME` [001] → INR 2,50,001–3,00,000 → results [001] |
| Conflicting | Query → `TEST-Q-STATE` [002] → Gujarat → `TEST-Q-HOSTEL` [002] → living at home → results [] |
| Skip all | Query → `expense_type` [001, 002] → unsure → `TEST-Q-STATE` [001, 002] → unsure → `TEST-Q-STAGE` [001, 002] → unsure → `TEST-Q-INCOME` [001, 002] → unsure → results [001, 002] |
| View now | Query → `expense_type` [001, 002] → unsure → `TEST-Q-STATE` [001, 002] → view results → results [001, 002] |
| Both | Query → `expense_type` [001, 002] → both → `TEST-Q-STATE` [001, 002] → view results → results [001, 002] |
| Tuition | Query → `expense_type` [001, 002] → tuition → `TEST-Q-STATE` [001] → view results → results [001] |

Reprint the trace with `uv --directory backend run --locked pytest -q -s tests/test_question_selector.py`.

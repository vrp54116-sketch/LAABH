# LAABH Guided Search: Expense-Intent Rules & Expected Transitions

This document records the deterministic expense-intent parsing rules and expected `SearchState` transitions implemented in [`backend/app/guided_search/`](../backend/app/guided_search/__init__.py) and [`frontend/lib/searchState.ts`](../frontend/lib/searchState.ts).

## 1. Expense-Intent Parsing (English, Hindi, Hinglish, Mixed-Script)

The parser in [`expense_parser.py`](../backend/app/guided_search/expense_parser.py) uses a reviewed multilingual phrase list (`REVIEWED_PHRASE_LIST`) and clause-scoped deterministic rules:

| Input Example | Script / Language | Expected Intent | Skips Expense Question? | Notes |
| --- | --- | --- | --- | --- |
| `Mujhe college ki fees bharne mein dikkat ho rahi hai.` | Hinglish | `ambiguous` | No (triggers `expense_type`) | Broad college-fees request; education stage `college` is recorded as an unconfirmed suggestion. |
| `मुझे कॉलेज की फीस भरने में दिक्कत हो रही है।` | Hindi (Devanagari) | `ambiguous` | No (triggers `expense_type`) | Non-Roman broad college-fees equivalent. |
| `मुझे college की fees भरने में problem हो रही है` | Mixed-script | `ambiguous` | No (triggers `expense_type`) | Mixed Devanagari + Latin broad college-fees case. |
| `Sirf tuition fees` / `सिर्फ ट्यूशन फीस` / `सिर्फ tuition fees` | Hinglish / Hindi / Mixed | `tuition` (`explicit=True`) | Yes | Explicit tuition-only; excludes hostel-only and combined-only programmes. |
| `Hostel nahi, bas fees` / `हॉस्टल नहीं, बस फीस` / `Hostel नहीं, bas fees` | Hinglish / Hindi / Mixed | `tuition` (`avoid_hostel=True`) | Yes | Clause-scoped negation suppresses hostel terms in retrieval and avoids `TEST-Q-HOSTEL` and hostel programmes. |
| `PG ka rent aur tuition` / `पीजी का किराया और ट्यूशन` / `PG का rent और tuition` | Hinglish / Hindi / Mixed | `combined` (`explicit=True`) | Yes | Keeps both `tuition` and `accommodation` needs; surfaces combined (`TEST-003`, `TEST-004`, `TEST-008`) and component matches (`TEST-001`, `TEST-007`). |
| `living costs only` / `केवल छात्रावास का किराया` | English / Hindi | `accommodation` (`explicit=True`) | Yes | Living/accommodation costs only. |
| `Dono` / `दोनों` / `both` | Hinglish / Hindi / English | `combined` **only** when `question_context == "expense_type"` | N/A (answer) | Outside `expense_type` context (standalone query or another question such as `TEST-Q-HOSTEL`), treated as `ambiguous` and never guessed as `combined`. |
| `unsure` / `pata nahi` / `पता नहीं` | English / Hinglish / Hindi | `unsure` | Marks skipped when answering | Keeps all expense paths open without falsely filtering schemes. |

## 2. Typed Session State & Privacy Boundary

`SearchState` is kept strictly in memory for the current session (no user accounts, no persistent storage of user details, no login or identification):

- `original_query`: Original user search text.
- `locale`: `"en" | "hi" | "hi-Latn"`.
- `confirmed_answers`: Map keyed by stable field ID (`expense_type`, `state`, `education_stage`, `accommodation_type`, `annual_family_income`, `age`, `sector`).
- `skipped_questions`: List of skipped question IDs.
- `cleared_fields`: Explicit inferred fields cleared by the user so they are not re-applied from `original_query`.
- `inferred_suggestions`: Typed hints inferred from the query (`explicit=True` auto-resolves the field; `explicit=False` guides without locking).
- `editing_question_id`: Focused question ID when backtracking.
- `revision`: Monotonically increasing revision integer incremented on every state mutation.

## 3. Dependency Graph & Expected Transitions

| Action | Expected Behavior & Invalidation | Revision |
| --- | --- | --- |
| `new_query` | Resets `confirmed_answers`, `skipped_questions`, `cleared_fields`, `editing_question_id`; sets `original_query`, extracts `inferred_suggestions`, runs retrieval + rule evaluation, computes `candidates`, `active_document_requirements`, and `next_question`. | `revision + 1` |
| `answer` (structured `option_id`) | Sets `confirmed_answers[field]`, removes any skip on that question, invalidates dependent fields if precondition fails, recomputes candidates/docs/next question. Repeated clicks on the already-confirmed value return `no_op`. | `revision + 1` (`unchanged` on `no_op`) |
| `answer` (plain `text`) | Matches option IDs, localized labels, curated synonyms, or numeric ranges. If `unsure`, skips question. If >= 2 options are plausible (e.g. `"hostel"` for `TEST-Q-HOSTEL` or `"Dono"` outside `expense_type`), returns `ambiguous` with `supported_options` without guessing. If unmatched (e.g. `"drip irrigation"` on `TEST-Q-HOSTEL`), returns `unmatched` with `pending_new_query_confirmation` without wiping the active search. | `revision + 1` on resolved/skip; `unchanged` on `ambiguous`/`unmatched`/`no_op` |
| `skip` | Records question ID in `skipped_questions` and advances `next_question`. Repeated click on an already-skipped question returns `no_op` and does not skip the next question. | `revision + 1` (`unchanged` on `no_op`) |
| `edit` | With `value=None`, sets `editing_question_id` (backtracking) while preserving all other confirmed answers. With `value` set, updates `confirmed_answers[field]` and invalidates only dependent fields. Switching `expense_type` from `both` to `tuition` invalidates `accommodation_type`, excludes `TEST-002`/`TEST-003`/`TEST-007`, and removes hostel-specific documents (`TEST-DOC-003`, `TEST-DOC-004`, `TEST-DOC-009`, `TEST-DOC-010`) while preserving independent answers such as `state` (`Gujarat`). | `revision + 1` |
| `clear` | Removes `field` from `confirmed_answers`, `inferred_suggestions`, and `skipped_questions` (adding to `cleared_fields` if inferred), invalidates only dependent fields, and recomputes candidates/next question. | `revision + 1` |
| `set_locale` | Changes UI `locale` while preserving `original_query`, `confirmed_answers`, `skipped_questions`, `inferred_suggestions`, and `cleared_fields`; returns localized labels/options/messages. | `revision + 1` (if locale changed) |
| `restart` | Clears query, answers, skips, and suggestions while preserving `locale` and monotonically incrementing `revision` so pre-restart in-flight network responses remain stale. | `revision + 1` |

## 4. Stale Out-of-Order Network Response Protection

[`SearchSessionController`](../frontend/lib/searchState.ts) assigns a monotonic `request_id` (`req-1`, `req-2`, ...) to every dispatched transition and rejects any response where `seq < latestRequestSeq`, `response.revision < state.revision`, or `response.request_id !== expectedRequestId`. Identical in-flight clicks are coalesced cleanly.

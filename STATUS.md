# LAABH status

## Step 01 — Local scaffold

Created the Next.js frontend, FastAPI backend, Python test suite and UTF-8
runtime fixture. Initialized the local Git repository after adding exclusions.

## Step 02 — LAABH v1 runtime contract

- Added [CONTRACT.md](CONTRACT.md), seven Draft 2020-12 schemas, and a validator
  shared by fixture and release modes. Converted the source registry for the
  12 linked synthetic schemes to the required `sources/registry.csv` format.
- Validated `fixtures/runtime/` successfully. The intentionally broken
  retrieval fixture failed with exit status 1 and identified the missing
  scheme ID.
- The locked backend suite passed all 55 tests, including 11 contract cases
  covering shape, dates, sorting, cross-file references, and release mode.
  This run resolved the runtime fixture failures recorded below.
- Release mode passed with synthetic verified test records. The final
  data-team runtime awaits validation when supplied.

## Step 02 — Environment config, `check_config`, and provider spec prep

- Added [`backend/app/settings.py`](backend/app/settings.py) using Pydantic `SecretStr` for `BHARATGEN_API_KEY`, loading `backend/.env` from the absolute path derived from the settings module (`DEFAULT_ENV_FILE`) with real process environment precedence, and defaulting `LAABH_DATA_MODE=sample` and `LAABH_SEARCH_MODE=local`.
- Wired FastAPI lifespan and initial `app.state.settings` in [`backend/app/main.py`](backend/app/main.py) without exposing credentials in routes, logs, or responses.
- Implemented `python -m app.check_config` in [`backend/app/check_config.py`](backend/app/check_config.py) to report only boolean configuration flags, selected modes, and missing field names, exiting `0` when keys are missing so local development remains unblocked.
- Created [`backend/.env.example`](backend/.env.example) with blank `BHARATGEN_API_KEY`, `BHARATGEN_EMBEDDING_URL`, and `BHARATGEN_MODEL_ID` plus `LAABH_DATA_MODE=sample` and `LAABH_SEARCH_MODE=local`; created `backend/.env` from the template when absent; added `!.env.example` to [`.gitignore`](.gitignore) and verified `backend/.env` is ignored (`!!`) and untracked.
- Created [`docs/provider-spec.md`](docs/provider-spec.md) with placeholder-only sections marked `unknown` for official service host, endpoint, method, authorization format, request/response examples, role handling, and limits.
- Documented virtual environment activation and backend restart steps for macOS and Windows in [`PROJECT.md`](PROJECT.md).

### Checks run

- `uv --directory backend run --locked pytest tests/test_routes.py tests/test_settings.py -v`: **10 passed** (CWD independence, missing config local-dev behavior, process env precedence, `SecretStr` redaction, dummy secret non-leakage, disposable CLI `check_config`, two-CWD FastAPI startup path check, `/` and `/health` routes).
- `uv --directory backend run --locked pytest --tb=no -q`: **45 passed, 2 failed** (both failures are pre-existing in `tests/test_runtime_contract.py`: `test_loads_local_v1_fixture` and `test_rejects_broken_v1_retrieval_reference`, outside this step's scope).
- `python -m app.check_config` from `backend/` (default and disposable `BHARATGEN_API_KEY` env) exited `0` without printing any secret; FastAPI `app.main` startup from `/tmp` and `frontend/` both selected `backend/.env`.
- Path-only Git checks confirmed `backend/.env` is ignored by `.gitignore` (`*.env`) and untracked (`git ls-files -- backend/.env` empty, `git status --ignored --porcelain` shows `!! backend/.env`).

### Blockers & next steps

- Official BharatGen Param 2 Embedding API host, endpoint, auth header format, payload schema, role handling, and limits remain `unknown` until event instructions are provided.
- User action: edit `backend/.env` privately using the instructions on page 2 of your guide, then restart the backend.

## Batch 1 — Param 2 embedding adapter

- Added the backend query/document embedding interface, the gated Param 2
  adapter, and the manual `python -m app.check_embedding` command.
  [Provider check instructions](docs/provider-check.md).
- All 63 backend tests passed, including 34 synthetic HTTP and diagnostic
  cases and 8 catalogue loader cases. The offline dependency lock check passed.
- Sample mode loaded 12 schemes, 13 rules, 7 questions, 15 checklist
  entries, 12 sources, 13 evidence rows, and 24 retrieval rows.
- The v1 validator passed the synthetic fixture, including a temporary copy
  containing just the seven v1 data files. The catalogue loader accepted the
  full local sample and rejected the seven-file copy because it still
  requires the legacy `schemes.csv` and `sources/registry.jsonl` inputs.
  The diagnostic runs independently of either layout.
- The diagnostic exited 1 with `missing_configuration` and dimension 0.
  Zero real requests were made. The live request remains pending the
  official HTTPS endpoint and method, authentication format, model ID,
  payload and role format, limits, and response mapping.

## Step 03–04 — Fictional sample set & replaceable catalogue interface

- Built the 12-record fictional development fixture set (`TEST-001`..`TEST-012`, `review_status: "sample"`, `.invalid` / `null` application links) under `fixtures/runtime/` conforming to [CONTRACT.md](CONTRACT.md) (`schemes.json`, `eligibility/rules.json`, `questions/question-bank.json`, `documents/checklists.json`, `sources/registry.csv`, `sources/evidence.jsonl`, `multilingual/retrieval.jsonl`, plus `utf8.txt`), covering tuition, accommodation, combined expenses, near-duplicates (`TEST-001` / `TEST-004`), multiple states (`Gujarat`, `Rajasthan`, `Maharashtra`, `Puducherry`), an expired window (`TEST-009`), unrelated sectors (`TEST-010`..`TEST-012`), Latin and Devanagari scripts, an uncertain eligibility clause (`TEST-005`), a school-age near-match (`TEST-006`), a private hostel with conditional evidence (`TEST-007`), and distinct expense choices (`TEST-Q-EXPENSE`).
- Kept development queries outside searchable material in [`docs/dev-queries.json`](docs/sample-contract.md) and documented contract notes in [`docs/sample-contract.md`](docs/sample-contract.md).
- Implemented the normalized internal types and replaceable `Catalogue` interface in [`backend/app/catalogue/`](backend/app/catalogue/__init__.py) with all file paths and external JSON/JSONL/CSV parsing isolated in [`backend/app/catalogue/adapters.py`](backend/app/catalogue/adapters.py).
- Aligned the adapter strictly to the seven `CONTRACT.md` v1 files (removing legacy `schemes.csv` and `sources/registry.jsonl`), enforcing strict `sample` (`fixtures/runtime/`) vs `real` (`laabh-data/runtime/`) isolation with no fallback, explicit CSV header checks (`source_id`, `final_url`), line-by-line JSONL parsing, unsafe path/symlink rejection, duplicate ID and dangling reference rejection, `TEST-` ID rejection in `real` mode, and a deterministic read-only SHA-256 fingerprint excluding non-runtime files.
- Loader test command: `uv --directory backend run --locked pytest tests/test_catalogue.py -v`

## Resumable search index & candidate retrieval

- Added deterministic Unicode token normalization and script detection in [`backend/app/text_norm.py`](backend/app/text_norm.py) (`TEXT_VERSION = "laabh-passage-v1"`, preserving combining marks such as Devanagari/Gujarati matras).
- Added [`backend/app/indexing.py`](backend/app/indexing.py) and CLI [`backend/app/build_index.py`](backend/app/build_index.py) (`python -m app.build_index`) supporting strict isolation per `(data_mode, search_mode)` under git-ignored `backend/indexes/`:
  - Extracts only approved catalogue fields (`name`, `alias`, `problem_description` from `summary`, `benefit` from `benefits`) and approved multilingual `retrieval` entries, identifiable by `scheme_id`, `language`, and `field`. Excludes test labels, user answers, raw contact details, URLs, and internal issues.
  - Local baseline builds a deterministic TF-IDF keyword index labeled `"local keyword search"`.
  - Param 2 mode calls only the documented `Embedder` / `Param2Adapter` interface, computes pre-flight workload estimates prior to live calls, groups uncached passages within documented batch/char limits, persists completed batches atomically for safe resume after interruption, caches unchanged passages, records `data_fingerprint`, `model`, `search_mode`, `data_mode`, `text_version`, and `dimensions` in `manifest.json`, and commits snapshots atomically so failed rebuilds preserve any existing valid index.
- Added the shared backend search interface in [`backend/app/search.py`](backend/app/search.py) (`SchemeSearchEngine`, `search_schemes`, `SearchConfig`, `SearchScope`):
  - Embeds user search queries once (`role="query"`) in Param 2 mode and computes NumPy cosine similarity, rejecting inconsistent dimensions, zero vectors, and non-finite values, with `similarity_is_eligibility_probability = False`.
  - Collapses repeated passages by `scheme_id` keeping the strongest supporting passage and its language, applies configurable similarity thresholds (`SearchConfig`), preserves deterministic `(-similarity_score, scheme_id)` ordering on ties, and applies explicit `SearchScope` restrictions separately from meaning (using `confirmed_domicile`—never `place_of_study` or a state named in query text—for domicile requirements) without any secondary reranking model.
- Added 12 tests in [`backend/tests/test_indexing_and_search.py`](backend/tests/test_indexing_and_search.py) covering approved-field filtering, normalization, workload estimation, batching & resume, additions/edits/removals/failed rebuilds, mode/dataset isolation, dimension/zero/NaN rejection, passage collapsing, deterministic ties, `place_of_study` vs `confirmed_domicile`, weak matches, duplicates, and irrelevant requests.

### Sample keyword build & manual Param 2 build command

- Executed sample local keyword build (`uv --directory backend run --locked python -m app.build_index`):
  - `data_mode=sample`, `search_mode=local`, `label='local keyword search'`, `model=local-keyword-v1`, `text_version=laabh-passage-v1`, `dimensions=285`, `passages=85`, `schemes=12`, `fingerprint=2194465a1a43...`.
- Manual Param 2 workload estimate (safe dry-run without live calls):
  - `uv --directory backend run --locked python -m app.build_index --search-mode param2 --estimate-only`
- Manual Param 2 index build (once official `docs/provider-spec.md` protocol, `BHARATGEN_API_KEY`, `BHARATGEN_EMBEDDING_URL`, `BHARATGEN_MODEL_ID`, and `LAABH_SEARCH_MODE=param2` are configured in `backend/.env`):
  - `uv --directory backend run --locked python -m app.build_index`
  - Or with explicit mode/limit flags from `backend/`: `python -m app.build_index --data-mode <sample|real> --search-mode param2 --max-batch-size <documented_limit>`

### Checks run

- `uv --directory backend run --locked pytest tests/test_catalogue.py tests/test_param2.py tests/test_runtime_contract.py tests/test_indexing_and_search.py -v`: **65 passed** (including all 12 new indexing and search tests).
- Note: Full `pytest` collection currently errors on `tests/test_routes.py` and `tests/test_settings.py` because `backend/app/main.py` imports `GuidedSearch` from `app.guided_search`, which resolves to the `backend/app/guided_search/` package directory rather than `backend/app/guided_search.py` (pre-existing/external module collision outside this step's files).

## Step 05 — Pure rule evaluator & evidence-backed decisions

- Implemented the pure, deterministic rule evaluator in [`backend/app/eligibility/`](backend/app/eligibility/__init__.py) ([`models.py`](backend/app/eligibility/models.py) and [`evaluator.py`](backend/app/eligibility/evaluator.py)) with zero I/O and no dynamic code execution (`eval`/`exec` are never used).
- Implemented Kleene three-valued logic (`pass`, `fail`, `unknown`) across nested `all`, `any`, and `none` (`NOT(any)`) groups and v1 leaf operators (`eq`, `in`, `lt`, `lte`, `gt`, `gte`), rejecting `bool`/`NaN`/`Inf` numeric coercion.
- Preserved each rule's `subject`, `unit`, `period`, `exceptions`, and `date_context`, returning per-condition status (`pass`/`fail`/`unknown`), reason, `evidence_ids`, official references, and missing question fields.
- Kept non-eligibility concerns strictly separate:
  - Unrecognized units (`unrecognized_unit`), missing evidence (`missing_evidence`), unhandled exceptions (`unhandled_exception`), unsupported operators (`unsupported_operator`), missing periods (`missing_period`), and unknown residence (`unknown_residence`) are classified separately; unsupported operators, unrecognized units, missing periods on monetary/periodic rules, missing evidence, and unresolved exceptions route to `"Official review needed"` and surface unresolved conditions with official source links.
  - Closed or upcoming windows change `availability` (`closed`/`upcoming`) without altering qualification or condition outcomes.
  - Missing certificates affect `readiness` (`missing_documents`) separately from eligibility, with `alternative_group` proof groups (`HOSTEL_PROOF`) satisfied when any member document is held.
  - Combination restrictions (such as `TEST-001` / `TEST-004` non-stacking) are evaluated and surfaced so overlapping benefits are not promised together.
  - Enforced the four non-promissory decision labels (`"Potential match"`, `"More information needed"`, `"Criterion not met"`, `"Official review needed"`) with a non-guarantee disclaimer and a `to_results_view()` projection carrying stable `rule_id`, `field`, `decision`, and `evidence_ids`.
- Added 35 tests in [`backend/tests/test_eligibility.py`](backend/tests/test_eligibility.py) covering nested `all`/`any`/`none`, inclusive INR 100,000 boundaries (99,999 / 100,000 / 100,001) and missing period, strict limits (`lt`, `gt`, `gte`), unknown domicile, missing certificate readiness separation, unsafe operator / code-in-data rejection with official references, `subject`/`exceptions`/`date_context`, unrecognized units and missing evidence, closed window (`TEST-009`), alternative proof group (`TEST-007` `HOSTEL_PROOF`), non-stacking restriction (`TEST-001` / `TEST-004`), and results-view projection.

### Checks run & Step 05 checkpoint

- `uv --directory backend run --locked pytest -v`: **110 passed, 0 failed, 0 skipped** (includes all 35 tests in `tests/test_eligibility.py`).
- `uv --directory backend run --locked python -m app.runtime_contract`: passed for `fixtures/runtime` (exit 0).
- Sample 12-scheme evaluation check (`evaluate_scheme_bundle` over `TEST-001`..`TEST-012` as of `2026-12-17` with `expense_type='tuition'`, `education_stage='college'`, `state='Gujarat'`, `annual_family_income=200000`):
  - Condition counts across 13 rules (36 conditions): **19 passed, 7 failed, 10 unknown (total 36)**; combination conflict detected for `TEST-001` / `TEST-004`; `TEST-009` remained `"Potential match"` with `availability=closed`.
- Untested items at Step 05: live `laabh-data/runtime/` release rules (awaiting data-team transfer) and frontend rendering of the results-view payload (scheduled in later UI steps).

## Batch 2 — FastAPI search checkpoint

- Added `GET /api/health`, `POST /api/search`, and `GET /api/schemes/{id}`
  with validated payloads and matching local Next.js rewrites. The existing
  guided page still uses its transition route.
- Verified the recorded HTTP test-client flow against the local sample
  index. Revision 1 asked for expense type with six candidates. Revision 2
  accepted the returned tuition option and asked for state with five
  candidates. Revision 3 accepted the returned Gujarat option and showed
  three schemes. Revision 4 returned `no_match` with zero candidates.
  Scheme details resolved from the IDs in the responses.
- The backend suite passed **142 tests**, including **14 API cases** for the
  sample flow, locale-independent choices, invalid input, missing local and
  Param 2 indexes, unknown IDs, origin restrictions, manual review,
  conditional evidence, and reuse with a fake query embedder. The Next.js
  production build, type check, and three frontend state tests passed.
  The production route manifest contained all three rewrites.
- The v1 fixture validator passed. The API tests loaded and indexed a copy
  containing exactly the seven v1 runtime data files with no
  `laabh-data/` directory. Real mode reported the missing catalogue without
  using sample data. No v1 schema changes were needed.
- Local search, clarification, scheme details, checklist state, and evidence
  worked without provider access. Live Param 2 search still needs the
  official protocol, credentials, and a compatible document embedding
  index. The final team runtime also remains pending. No live provider
  requests were made during these checks.
- The sample request, response, and repeatable test command are in
  [docs/api.md](docs/api.md).

## Guided expense-intent parsing & preserved-answers state transitions

- Implemented the multilingual expense-intent parser in [`backend/app/guided_search/expense_parser.py`](backend/app/guided_search/expense_parser.py) with a reviewed phrase list (`REVIEWED_PHRASE_LIST`) and deterministic clause-scoped negation, conjunction, restriction, and question-context rules across English, Hindi (Devanagari), Hinglish, and mixed-script inputs.
- Implemented multilingual local retrieval in [`backend/app/guided_search/retrieval.py`](backend/app/guided_search/retrieval.py) and typed in-memory `SearchState` + deterministic transitions (`new_query`, `answer`, `skip`, `edit`, `clear`, `restart`, `set_locale`) in [`backend/app/guided_search/state.py`](backend/app/guided_search/state.py) and [`backend/app/guided_search/engine.py`](backend/app/guided_search/engine.py), exposed via `/api/search/meta` and `/api/search/transition` in [`backend/app/guided_search/router.py`](backend/app/guided_search/router.py).
- Implemented the Next.js API proxy routes ([`frontend/app/api/search/transition/route.ts`](frontend/app/api/search/transition/route.ts), [`frontend/app/api/search/meta/route.ts`](frontend/app/api/search/meta/route.ts)), in-memory `SearchSessionController` with stale-response rejection and repeated-click coalescing ([`frontend/lib/searchState.ts`](frontend/lib/searchState.ts)), and the multilingual guided search UI ([`frontend/components/GuidedSearch.tsx`](frontend/components/GuidedSearch.tsx)).
- Recorded expected transitions and intent rules in [`docs/guided-search-transitions.md`](docs/guided-search-transitions.md).

### Checks run

- `uv --directory backend run --locked pytest tests/test_guided_search.py -v`: **11 passed** (covering broad college-fees ambiguity, `"Sirf tuition fees"`, contextual `"Dono"`, `"Hostel nahi, bas fees"`, `"PG ka rent aur tuition"`, Devanagari and mixed-script cases, switching both costs to tuition only while preserving domicile and removing hostel docs, UI language switching, backtracking, repeated clicks, skipped questions, ambiguous/short-reply protection, and FastAPI routes).
- `uv --directory backend run --locked pytest --tb=no -q`: **142 passed, 0 failed**.
- `node --test frontend/tests/searchState.test.ts`: **3 passed** (out-of-order stale response rejection, repeated-click coalescing and duplicate skip protection, locale preservation, and short-reply confirmation guard).
- `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run typecheck` and `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build`: passed cleanly.

## Guided question selector

- Added one-question-at-a-time selection to both search APIs and the guided
  page. Broad expense requests start with `expense_type` and fixed localized
  options. Specific expense requests proceed directly to relevant follow-ups.
- Simulated supported options against unresolved rules and checklist triggers.
  Prioritized average shortlist and checklist impact, then decision resolution,
  sensitivity, and number of choices. Income prompts use ranges.
  [Scoring logic and reproducible trace](docs/question-selector.md).
- The fee/hostel/irrigation trace terminated for ambiguous, specific, conflicting,
  and skip-all flows. The irrigation record stayed out of every shortlist.
  `unsure` retained both expense groups, and `view_results` ended questioning
  with the current results. Indexed local search also retained both groups for
  a broad paraphrase with weak keyword overlap.
- Checks passed with **145 backend tests**, **3 frontend state tests**, the v1
  runtime contract validator, frontend type checking, and the production build.
  These checks used synthetic records.

## Desktop guided-search workspace

- Replaced the single-column interface with a dark LAABH workspace, an
  original bridge mark, locally bundled Lucide icons, and system typography
  with Devanagari fallbacks. The Tailwind theme holds the palette, spacing,
  type scale, radii, panel dimensions, and desktop breakpoint.
- The desktop shell opens with a 220 px navigation rail and a shortlist
  pane sized at 28% of the viewport, clamped to 320–430 px. The centre
  expands when either side closes. Panel and step transitions respect
  reduced-motion preferences.
- The welcome screen has one composer and a college-fees example. It leads
  into the existing FastAPI guided search, including clarification,
  shortlist, unavailable, and retry states. Language changes work in
  English, Hindi, and Hinglish. Shortlisted records show benefits, documents,
  and evidence from the scheme detail endpoint. Sample records and their
  evidence are labelled as fictional and have no application links.
- Search state stays in browser memory. New search discards the current
  controller, including any in-flight response. The transition proxy marks
  responses `no-store`. Reloading and opening a fresh browser context after
  producing a shortlist both returned to welcome with zero results.

### Checks run

- Production build and TypeScript checks passed. The three frontend
  session-controller tests and all 11 backend guided-search tests passed.
- Chrome verified welcome, delayed searching, clarification, shortlisted
  sample evidence, language switching, retry after a simulated 502, panel
  resizing, reset, reload, and isolation in a separate browser context.
- No horizontal or page-level vertical overflow at 1024×768, 1280×800,
  1440×900, and 1920×1080. The shortlist scrolled inside its pane. At
  320 px and 390 px, the layout stacked and used normal vertical page
  scrolling with no horizontal overflow. The language selector was widened
  after a visual check caught clipping.
- Browser verification used the local sample catalogue. Live programme
  records and provider-backed search remain outside this check.

## Handoff

Completed the desktop workspace against the sample runtime. Keep all files on this laptop until
both people finish step 20. Keep credentials private and add the official
instructions without the key to [the provider specification](docs/provider-spec.md).

## Search composer and FastAPI integration

- Connected the single multiline composer to `/api/search` through the
  typed client. The client also uses `/api/health` and `/api/schemes/{id}`.
  The only frontend environment setting is `LAABH_BACKEND_URL`.
- Centred the composer on first use and placed it below the guided steps
  after submission. The three fictional prompts fill an editable draft.
  Enter submits, Shift+Enter inserts a newline, and input-method composition
  is guarded. Voice typing help explains device keyboard dictation.
- Likely identifiers and contact details block submission in the browser.
  Users can remove flagged details and review the phrase before sending it.
  The app keeps draft and structured choices in memory. FastAPI uses the
  structured choices for clarifications and evaluation, while the embedding
  path receives only the normalized search phrase. No form analytics were added.
- Requests coalesce duplicate submissions and reject stale responses.
  Unavailable searches keep their drafts and offer retry and edit actions.
  The rail shows data mode and retrieval mode separately.

### Checks run

- Rebuilt the local sample index and restarted the isolated FastAPI server.
  The college-fees prompt returned HTTP 200, `clarify`, 8 candidates, and
  `expense_type`. Tuition-only returned `clarify`, 5 candidates, and
  `state`. The telescope prompt returned `no_match` and 0 candidates.
- In the browser, verified sample selection, Shift+Enter, Enter, the
  clarification and shortlist, voice typing help, privacy correction, and
  draft preservation on error. The simulated late first response left
  the second answer visible in the regression test.
- The served HTML, eight page assets, API response bodies and response
  headers contained no trace of the dummy provider credential installed
  in the sample backend. This check used local retrieval. Live Param 2
  and a native IME session were not exercised.
- Backend tests passed (145), frontend tests passed (5), and the frontend
  type check and production build passed.

## Scheme evaluation, readiness checklist & printable action summary

- Added `scheme_evaluation()` and `readiness_for()` helpers to
  [`backend/app/search_flow.py`](backend/app/search_flow.py):
  `scheme_evaluation()` wraps `evaluate_resolved_scheme` with scheme detail,
  rules, evidence, sources, and answers; `readiness_for()` wraps
  `evaluate_readiness` with held document IDs, answers, checklist path, and
  rule-level triggers so conditional documents awaiting an answer are reported
  as not-yet-applicable, never missing. Both keep intake-window availability
  separate from personal conditions.
- Added `ReadinessRequest` pydantic model to
  [`backend/app/api_models.py`](backend/app/api_models.py) with
  `held_document_ids`, `answers`, and `path` (`fresh`/`renewal`).
- Added `GET /api/schemes/{id}/evaluation` and `POST
  /api/schemes/{id}/readiness` to [`backend/app/api_routes.py`](backend/app/api_routes.py),
  ordered before `GET /api/schemes/{id}` so FastAPI route matching is correct.
  Evaluation returns conditions, official references, availability, and a
  default readiness snapshot; readiness accepts held documents and returns
  per-document applicability plus alternative-group satisfaction.
- Added 9 backend tests in [`backend/tests/test_search_api.py`](backend/tests/test_search_api.py)
  covering evaluation structure/evidence/availability, closed-window vs
  failed-condition separation, upcoming-window needs-confirmation, readiness
  held-document counting, alternative-group satisfaction, and
  not-yet-applicable conditional documents.
- Frontend: added `SchemeEvaluation`, `OfficialReference`, `SchemeCondition`,
  `SchemeAvailability`, `SchemeDocumentCheck`, `SchemeAlternativeGroup`,
  `ReadinessPayload` types plus `schemeEvaluation()` and `schemeReadiness()`
  API calls to [`frontend/lib/searchApi.ts`](frontend/lib/searchApi.ts).
- Added [`frontend/components/DocumentsChecklist.tsx`](frontend/components/DocumentsChecklist.tsx):
  interactive tick-in-memory checklist separating mandatory vs conditional
  documents, alternative proof groups (`HOSTEL_PROOF`), truthful held counts,
  and not-yet-applicable states for unresolved triggers.
- Added [`frontend/components/ActionSummary.tsx`](frontend/components/ActionSummary.tsx):
  printable summary with scheme name, decision, eligibility status, document
  readiness held count, window status, next steps, and a fictional-record
  disclaimer; excludes raw profiles and personal identifiers; keeps checklist
  completion separate from eligibility.
- Extended [`frontend/components/GuidedSearch.tsx`](frontend/components/GuidedSearch.tsx)
  `SchemeCard` to fetch evaluation on detail open, render conditions, sources,
  availability, DocumentsChecklist, and ActionSummary; sample records are
  labelled fictional with no application links; print styles added to
  [`frontend/app/globals.css`](frontend/app/globals.css).
- Added new WORKSPACE_STRINGS keys (`actionSummary`, `printSummary`,
  `schemeName`, `eligibility`, `eligibilityNote`, `documents`,
  `checklistComplete`, `checklistIncomplete`, `actions`, `actionApply`,
  `actionNotAvailable`, `actionVerify`, `actionOfficial`, `sampleDisclaimer`,
  `fictionalNotice`, `sources`) in English, Hindi, and Hinglish.

### Checks run

- `uv --directory backend run --locked pytest --tb=no -q`: **153 passed, 0 failed** (includes all 9 new API tests).
- `cd frontend && npx tsc --noEmit`: passed cleanly.
- `cd frontend && npx next build --webpack`: compiled successfully, TypeScript check passed.
- `cd frontend && node --test tests/searchApi.test.ts tests/searchState.test.ts`: **5 passed**.
- No live BharatGen Param 2 requests were made. Sample records remain
  `review_status: "sample"` and are labelled fictional.

### Blockers & next steps

- Official BharatGen Param 2 Embedding API host, endpoint, auth header format,
  payload schema, role handling, and limits remain `unknown` until event
  instructions are provided.
- User action: edit `backend/.env` privately
  using the instructions on page 2 of your guide, then restart the backend.

## Handoff

Completed the scheme evaluation, readiness checklist, and printable action
summary against the sample runtime. Keep all files on this laptop until both
people finish step 20. Keep credentials private and add the official
instructions without the key to [the provider specification](docs/provider-spec.md).

## Batch 3 — English, Hindi and Hinglish checkpoint

- Added locally editable interface copy and built-in English fallback for
  missing Hindi or Hinglish files. Language switching updates labels in
  place. The original query and selected IDs stay in memory.
- Verified the same fictional Hindi tuition request in all three interface
  languages. The Hindi-to-English switch kept `expense_type=tuition`,
  `TEST-Q-STATE`, and shortlist IDs `TEST-001` and `TEST-004`. In Chrome,
  the checklist selection and original fictional scheme name survived
  switching. Checked welcome, unsure, back, no-match, search error and retry,
  long Devanagari labels, 320/390 px layout, and browser-driven Hindi
  composition. Both optional locale-file absence checks passed.
- Backend tests passed (161), frontend tests passed (5), the production
  build passed, and the v1 runtime validator passed. The seven runtime files
  and schemas remain v1-compatible. Search API label maps are additive.
- The walkthrough used the sample catalogue and local keyword retrieval.
  The existing index needed a local rebuild before the walkthrough. Live
  provider matching, the team catalogue, physical Hindi keyboard input,
  and fluent-reader sign-off are pending.
- [Saved walkthrough and translation review list](docs/batch-3-walkthrough.md).
  Stopped at the sample walkthrough. Keep files on this laptop until both
  people finish step 20.

## Offline evaluation preparation

- Added blind prediction and offline scoring commands with a replaceable
  query adapter. The runner passes the same queries to the indexed keyword
  and Param 2 search paths. The label input is opened only by the separate
  scoring command, after loading saved predictions.
- Added eight fictional cases under `fixtures/evaluation/` for direct needs,
  mixed-language requests, ambiguous expenses, the inclusive income ceiling
  and the first amount above it, an irrelevant request, and missing proof.
  Runtime catalogue and index inputs exclude both evaluation files. No team
  answer file was inspected.
- Synthetic keyword smoke test covered eight reviewed cases with no missing
  predictions, errors or exclusions. It recorded 5/5 top-three hits, 2/2
  correct clarifications, 1/1 correct no-match, and 0/10 known-ineligible
  recommendations. The above-boundary case returned `manual_review`
  despite the fixture expecting `results`. The top-three metric credits its
  acceptable scheme ID independently of that action. These figures are for
  development fixtures.
- Param 2 remains unmeasured because the compatible index and official
  provider setup are pending. The offline integration test used a fake
  embedder to exercise the available Param 2 path and distinguish a failed
  embedding request from a successful no-match.
- All 165 backend tests and the v1 runtime validator passed.
  [Commands and scoring definitions](docs/evaluation.md).

## Pre-handoff and folder-transfer rehearsal

- **Active mode is sample data with local keyword retrieval**
  (`LAABH_DATA_MODE=sample`, `LAABH_SEARCH_MODE=local`). The pre-handoff
  guide records startup, versions, fixture inputs, repeatable checks and a
  teammate script. [Pre-handoff guide](docs/pre-handoff.md)
- **Passed** the production frontend build, 9 frontend tests, 171 backend
  tests and v1 fixture validation. A fresh temporary keyword index had 12
  fictional schemes, 85 passages and 285 dimensions.
- **Passed** the Chrome fee query, selecting both costs and editing to
  tuition only. Counts went from 8 to 5 after the edit and to 3 for Gujarat.
  Opened `TEST-001`, read its sample circular evidence, and checked the
  tuition receipt. The checklist changed from 0/1 to 1/1 held. The telescope
  query returned no matches, while the typed answer `college fees` kept the
  expense question open and requested a choice.
- **Passed** the incomplete-folder test. After building an index for the
  fictional copy, removed its `sources/evidence.jsonl`. The index builder
  exited 1 with the missing filename. The app reported unavailable with
  no results and left catalogue and search readiness false. Guided routes
  use the startup catalogue and returned 503. The normal test passed
  afterward, all 16 original fixture file hashes matched and
  `laabh-data/` was absent.
- **Failed configuration check** for the Param 2 diagnostic with
  `missing_configuration` and zero provider requests. **Untested** live
  Param 2, the teammate's actual catalogue, and Linux/Windows startup.
  The official protocol and private settings are pending. Stopped before
  importing records.

## Tab session privacy and service failure recovery

- Added opt-in recent searches and on-demand scheme bookmarks to the desktop
  sidebar and mobile menu. New tabs start anonymous with history off. The
  history retains up to five resumable searches in memory. Bookmarks open a
  scheme summary independently of the active profile. New search, Resume,
  Remove bookmark, Clear history, and Clear session were verified in Chrome.
- Search and scheme details carry the active catalogue fingerprint. A
  catalogue change discards the tab's saved entries, and a stale Resume is
  rejected by the API. A simulated sample-to-real switch cleared sample
  bookmarks. Reload and a fresh tab started empty.
- With the backend stopped, the browser offered retry guidance. Mocked missing
  catalogue, stale index, malformed input, timeout, rate limit, expired
  credentials and HTTP 500 each kept the search draft and showed a recovery
  action. None showed a no-match state. Param 2 stayed selected during mocked
  provider failures, and the legacy keyword transition refused Param 2 mode.
- Chrome's observed requests stayed on the frontend origin. Browser
  evaluation answers use a same-origin POST body. Chrome reported empty
  local storage, session storage and cookies. The repository has no tracked
  private settings, data or indexes. The examples have blank provider
  settings. A dummy-only build scan covered 23 browser assets. A distinctive
  dummy token sent through a loopback API search was absent from its response
  body, headers and server log. Mocked provider and unexpected exceptions
  also passed redaction checks. The real backend settings file stayed
  unopened. The review found no evidence of a real key leak.
- Application links are filtered to official HTTPS government hosts at the
  catalogue boundary and before rendering. Request and catalogue URLs cannot
  choose the embedding host. Live provider transport remains blocked pending
  the official protocol, and the real catalogue remains pending the team
  transfer.
- Checks passed with 178 backend tests, 9 frontend tests, the production build
  and the sample v1 runtime validator. Commands for restarting, rebuilding,
  and diagnosing the configured modes are in [Tab privacy and search recovery](docs/session-recovery.md).

## Motion and mobile accessibility

- Added a one-time entrance for the original bridge mark, a 260 ms
  composer move, and short question and shortlist transitions. The question
  staggers its first three visible choices. Reduced motion removes these
  animations. The match count animates when its value changes in a backend
  response. Pending answers have a distinct state from confirmed answers.
- Below the desktop breakpoint, the main view keeps the composer and one
  active question. Search details and earlier answers can be expanded in
  place. The Menu drawer and Matches and documents dialog move focus inside,
  support Escape and return focus to the opening button. The composer
  accounts for safe-area insets and a reduced visual viewport during typing.
  Visible field labels, text status labels, focus outlines and scoped number
  shortcuts support keyboard use. The interface uses the existing search,
  evidence and checklist requests and data-mode labels.

### Verification

- In Chrome, inspected the welcome screen, active question, drawer, shortlist,
  document details and focus indicators at 360, 768 and 1440 CSS pixels.
  Checked horizontal bounds and scroll reachability, including the final
  income question. At each width, completed the college-fees flow with the
  keyboard alone by choosing tuition, Gujarat, college and the income band,
  then opening the shortlist, expanding evidence and marking a document.
  The local sample backend returned three matches.
- Checked 200% pinch zoom and separately exercised a 720 × 450 CSS viewport
  with device scale factor 2 to test the reflow of a 1440 × 900 view at 200%.
  Fixed a wrapping requirement label and duplicate React keys on conditions
  in the document walkthrough. Inspected multiline Hindi input and an injected long Hindi scheme title,
  including an unbroken segment. A simulated 390 px visual viewport kept
  the focused composer field visible before and after the first question.
  Exercised both normal and reduced motion. Confirmed the bridge mark played
  once and an unchanged backend count did not animate.
- axe-core reported zero violations in 19 audited states across the four
  viewport configurations using WCAG 2.0 and 2.1 A/AA and best-practice rules.
  The frontend production build, type check and nine frontend tests passed.
  The v1 fixture validator and all 178 backend tests passed.
- Physical-device checks remain for iOS and Android software keyboards,
  native Hindi input and hardware safe-area spacing. Screen-reader speech
  and browser-menu zoom were also not exercised. Browser tests used the
  sample catalogue and local keyword retrieval.

## App freeze before transfer — 2026-12-17

- Active modes are `sample` and `local`. Installed the locked npm and uv
  dependencies from local caches in an isolated macOS arm64 copy containing
  the app and its fictional fixtures. The production Next.js and FastAPI
  services launched and both liveness routes responded. API readiness
  reported both catalogue and search ready.
- Resolved the provider status ambiguity. A configuration block now reports
  `untested` and exits 1. Mocked success reports `pass` with a vector dimension
  and exits 0. Mocked errors report `fail`. This run made zero live calls.
- The loader now rejects verified review status in sample mode. All 12
  schemes were fictional `TEST-` records with sample review status and
  no application URL in the loaded catalogue. V1 validation passed for
  12 schemes, 13 rules, 7 questions, 15 checklist entries, 12 sources,
  13 evidence rows and 24 retrieval rows. The cold keyword index had 85
  passages and 285 dimensions.
- Fixed checklist and action-summary readiness so both use the current
  tab's held documents. Removed stale server-snapshot guidance. Chrome
  completed the fee query, selected both costs, edited to tuition, chose
  Gujarat and opened the sample evidence. The tuition receipt and summary
  went from 0/1 to 1/1 and back. The telescope query returned no matches.
  The ambiguous typed response kept the expense clarification open.
  Alternate ports and the configured POST origin were used for this run.
- Fixed detailed income and age checks to use the same bracket comparisons
  as search. The scheme evaluation API passed the sample tuition ceiling
  with the bracket ending at the ceiling and failed the next bracket.
- Passed the production frontend build and TypeScript compilation, 9
  frontend tests and all 179 backend tests. The full suite passed the
  old fixture-validation and import-collection checkpoints. The test
  runners emitted a Node module-type warning and a Starlette HTTPX
  test-client deprecation warning.
- Git has no entries in its index. Reviewed the files eligible for
  tracking for credential patterns and contact data. Matching contact
  strings were synthetic tests. Private settings, transferred data,
  generated indexes and private evaluation inputs are ignored. Removed
  historical machine-specific home paths from the status notes.
- Reproduced the sample-only keyword evaluation. DEV-06 still returns
  `manual_review` where the fixture expects `results`, due to recorded
  concerns on its shortlisted records. See [EVALUATION.md](EVALUATION.md).
- Await the authorized folder transfer for compatibility checks and
  verified-data measurements, and event API documentation for live Param
  2. Linux, Windows and physical mobile startup/behavior were outside
  this run. [Developer handoff](APP_READY.md)

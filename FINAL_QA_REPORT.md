# LAABH Final Engineering & QA Report

**Review Date**: `2026-12-17`  
**Active Configuration**: `LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`  
**Integrated Dataset**: `47` canonical government schemes (`generated/real-runtime/` normalized read-only from `laabh-data/`, `33/33` SHA-256 checksums intact)

---

## 1. Root-Cause Defects Found & Fixed

During end-to-end engineering, browser QA, real citizen query testing, eligibility auditing, and blind evaluation, the following genuine defects were reproduced and fixed:

1. **Non-Domicile State Schemes Not Excluded in Guided Search (`backend/app/guided_search/engine.py`)**:
   - *Symptom*: Selecting `Maharashtra` left Karnataka, Andhra Pradesh, Telangana, Uttar Pradesh, and Kerala schemes in the shortlist (`8` results instead of `3`) because `44/47` real schemes have empty `rules.json` entries and `GuidedSearchEngine` did not check `scheme.jurisdictions`.
   - *Fix*: Enforced `scheme.jurisdictions` filtering against confirmed `permanent_residence` / `state` (excluding `IN-ALL` / `All India`) whenever a scheme lacks an explicit residence rule, and surfaced `Q-STATE-001` (`permanent_residence`) during clarification when surviving candidates are state-restricted.
2. **Hindi Devanagari Queries Missing English Scheme Records (`backend/app/text_norm.py`, `indexing.py`, `search.py`)**:
   - *Symptom*: Queries such as `"मुझे पढ़ाई के लिए आर्थिक सहायता चाहिए।"` and `EVAL-002` (`"असम में गरीब परिवार के लिए मासिक सहायता"`) returned `no_match` because `44/47` real schemes lack Devanagari retrieval rows.
   - *Fix*: Added deterministic cross-script concept expansion (`expand_local_tokens`) across English, Devanagari, and Hinglish plus domain-safe conversational stopword filtering, and rebuilt both `sample` and `real` local indexes (`tokenizer_version: 3`, `715` dimensions, `238` passages).
3. **Out-of-Vocabulary Query Inflation (`backend/app/search.py`)**:
   - *Symptom*: Queries mixing one generic keyword with out-of-scope domain nouns (`"How do I apply for a US student visa?"`, `"I need financial help for medical treatment."`, `"I am unemployed and looking for skill training."`) falsely matched schemes because `_cosine_similarities` re-normalized `q_vec` after dropping OOV words.
   - *Fix*: Scaled local similarity by in-vocabulary query norm coverage (`oov_coverage`) and set `DEFAULT_LOCAL_MIN_SIMILARITY = 0.11`.
4. **Inability Statement Falsely Negating Hostel (`backend/app/guided_search/expense_parser.py`)**:
   - *Symptom*: `"Hostel ka kharcha afford nahi kar sakta."` was misclassified as `avoid_hostel=True` because `"nahi"` fell within 4 tokens after `"hostel"`.
   - *Fix*: Added affordability marker guards (`afford`, `pay`, `bhar`, `utha`, etc.) so financial inability is never treated as hostel rejection; added `"hostel ka kharcha"`, `"clg ki fees"`, `"clg"`, and numeric income hint extraction.
5. **Domicile vs. Place-of-Study Conflation (`backend/app/guided_search/expense_parser.py`)**:
   - *Symptom*: State hint extraction picked the first state in fixed table order rather than distinguishing `"<state> se hoon"` from `"<state> mein padh raha hoon"`.
   - *Fix*: Added clause-level domicile vs. study-location classification so study-only states are never suggested as `permanent_residence`.
6. **Ambiguous Expense Recovery Across Jurisdictions (`backend/app/search_flow.py`)**:
   - *Symptom*: `EVAL-003` (`"College kharcha ke liye madad chahiye"` with `permanent_residence="Maharashtra"`) skipped `expense_type` clarification because a Karnataka hostel scheme in the top 10 suppressed recovery of `MH-DTE-PANJBARAO-001`.
   - *Fix*: Recovered all tagged `tuition` and `living` education schemes for ambiguous expense queries prior to jurisdiction filtering.
7. **Numeric Income Answers Causing HTTP 422 (`backend/app/search_flow.py`)**:
   - *Symptom*: Evaluation/API profiles passing numeric income strings (`"400000"`, `"900000"`) triggered HTTP `422` (`InvalidAnswer`) against bracket option IDs (`under_100000`, `100001_to_800000`, `above_800000`).
   - *Fix*: Added `_normalize_range_option` to map non-negative integer values cleanly into the matching `RANGES` bracket while still rejecting invalid non-numeric inputs with `422`.
8. **Stale Application Window Dates Not Marked Expired (`backend/app/search_flow.py`, `engine.py`, `GuidedSearch.tsx`)**:
   - *Symptom*: `GOA-CMS-DISABILITY-001` and `GOA-CMS-PMS-OBC-001` have `window.end: "2026-12-15"` with stale `window.status: "open"` (`as_of=2026-12-17`).
   - *Fix*: Passed `as_of=date.today()` in `scheme_evaluation` and checked `window.end < today` in `GuidedSearchEngine` + added an explicit `Application window closed / expired` badge on `SchemeCard`.
9. **UI/UX Defects (`GuidedSearch.tsx`, `DocumentsChecklist.tsx`, `ActionSummary.tsx`, `globals.css`, `locales/*`)**:
   - Removed duplicate `scheme.evidence` rendering when `evaluation.official_references` is loaded.
   - Replaced misleading `0 / 0 held · All required documents held` on schemes with `0` parsed documents with an honest unlisted-checklist notice.
   - Compacted active-session composer/workflow spacing so clarification choices, typed input, `Not sure`, and `View results now` fit above the fold at `1440x900`.
   - Fixed `+ Still needed` icon alignment, added empty-state copy for bookmarks, refined Kilo-inspired dark contrast/hover states, and styled `<select>` appearance to suppress double dropdown arrows.

---

## 2. Phase 2 — Real Citizen Query Results (`LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`)

| # | Query | Locale | Action | Count | Next Question (Suggestion) | Top Returned / Shortlist Behavior | Latency |
| --- | --- | --- | --- | ---: | --- | --- | ---: |
| 1 | `Mujhe college ki fees bharne mein dikkat ho rahi hai.` | `hi-Latn` | `clarify` | 24 | `expense_type` (`None`) | Broad education pool (`MH-DTE-RAJARSHI-001`, `AP-JNANABHUMI-RTF-001`, `KA-SSP-FEE-001`, ...) | `12.6 ms` |
| 2 | `Sirf tuition fees ke liye scholarship chahiye.` | `hi-Latn` | `clarify` | 10 | `permanent_residence` (`None`) | Tuition-only schemes (`AP-JNANABHUMI-RTF-001`, `TN-CMS-PMS-001`, `MH-DTE-RAJARSHI-001`, ...) | `5.8 ms` |
| 3 | `Hostel ka kharcha afford nahi kar sakta.` | `hi-Latn` | `clarify` | 5 | `permanent_residence` (`None`) | All 5 hostel schemes (`AP-JNANABHUMI-MTF-001`, `KA-SSP-HOSTEL-001`, `MH-DTE-PANJBARAO-001`, ...) | `4.7 ms` |
| 4 | `Main Maharashtra ka student hoon aur family income 2 lakh hai.` | `hi-Latn` | `clarify` | 10 | `permanent_residence` (`Maharashtra`) | Suggests `Maharashtra` (and `100001_to_800000` on income step) | `6.3 ms` |
| 5 | `मुझे पढ़ाई के लिए आर्थिक सहायता चाहिए।` | `hi` | `clarify` | 10 | `permanent_residence` (`None`) | Cross-script match to 10 education schemes | `5.8 ms` |
| 6 | `I need financial assistance for higher education.` | `en` | `clarify` | 10 | `permanent_residence` (`None`) | 10 higher-education schemes | `4.7 ms` |
| 7 | `Mere papa farmer hain unke liye koi yojana hai?` | `hi-Latn` | `clarify` | 4 | `permanent_residence` (`None`) | `CENT-PMKISAN-001`, `UK-AGRI-PMKMY-001`, `UK-SW-PENSION-001`, `NL-AGRI-001` | `4.9 ms` |
| 8 | `Mujhe apna small business start karna hai.` | `hi-Latn` | `clarify` | 3 | `permanent_residence` (`None`) | Includes `CENT-PMMY-001` (PM Mudra Yojana) | `4.4 ms` |
| 9 | `Meri mummy widow hain unke liye pension scheme chahiye.` | `hi-Latn` | `clarify` | 10 | `permanent_residence` (`None`) | Includes `HP-ESOMSA-WIDOW-001`, `HP-ESOMSA-OAP-001`, `UK-SW-PENSION-001`, `AS-KUSHAL-001` | `5.1 ms` |
| 10 | `I need financial help for medical treatment.` | `en` | `no_match` | 0 | `None` | Honest `no_match` (no general medical treatment schemes in DB) | `2.6 ms` |
| 11 | `Mujhe ghar banane ke liye madad chahiye.` | `hi-Latn` | `clarify` | 1 | `permanent_residence` (`None`) | `ML-CMHAP-001` (Chief Minister Housing Assistance Programme) | `4.2 ms` |
| 12 | `I am unemployed and looking for skill training.` | `en` | `no_match` | 0 | `None` | Honest `no_match` (no unemployment/skill-training schemes in DB) | `3.1 ms` |
| 13 | `Main Rajasthan se hoon lekin Maharashtra mein padh raha hoon.` | `hi-Latn` | `clarify` | 3 | `permanent_residence` (`Rajasthan`) | Suggests `Rajasthan`; confirming excludes Maharashtra-only schemes | `5.6 ms` |
| 14 | `Hostel nahi chahiye bas tuition fees.` | `hi-Latn` | `clarify` | 5 | `permanent_residence` (`None`) | 5 tuition schemes only (0 hostel schemes) | `4.5 ms` |
| 15 | `Mujhe tuition aur hostel dono ka kharcha chahiye.` | `hi-Latn` | `clarify` | 10 | `permanent_residence` (`None`) | Both tuition + hostel schemes | `5.4 ms` |
| 16 | `Hjshdhsj random nonsense.` | `en` | `no_match` | 0 | `None` | Honest `no_match` | `2.0 ms` |
| 17 | `What is the capital of France?` | `en` | `no_match` | 0 | `None` | Honest `no_match` | `2.1 ms` |
| 18 | `Scholarship.` | `en` | `clarify` | 10 | `permanent_residence` (`None`) | 10 scholarship schemes; clarifies state before shortlist | `3.9 ms` |
| 19 | `Meri income pata nahi hai.` | `hi-Latn` | `clarify` | 3 | `permanent_residence` (`None`) | Clarifies state for 3 income-mentioning schemes | `3.8 ms` |
| 20 | `mujhe clg ki fees bharne me dikat ho rhi h` | `hi-Latn` | `clarify` | 24 | `expense_type` (`None`) | Normalized `clg` -> `college`; clarifies `expense_type` | `5.7 ms` |

---

## 3. Phase 3 — Eligibility Intelligence Verification

Verified via automated tests (`backend/tests/test_real_integration.py` + `test_eligibility.py` + `test_search_api.py`):
- **Missing info never disqualifies**: Skipping `family_annual_income` keeps `MH-DTE-RAJARSHI-001` as a candidate (`needs_answers` / `More information needed`).
- **Confirmed ineligible schemes excluded**: `family_annual_income=900000` (`above_800000`) excludes `MH-DTE-RAJARSHI-001` (`<= 800,000`); confirming `Rajasthan` excludes `MH-DTE-RAJARSHI-001` and `MH-DTE-PANJBARAO-001`.
- **Domicile vs. study separated**: `"Main Rajasthan se hoon lekin Maharashtra mein padh raha hoon"` suggests `Rajasthan`, not `Maharashtra`.
- **Exact income comparisons**: `compare_integer_interval` enforces exact operators (`lte`, `lt`, `gt`, `gte`) and returns `unknown` when a bracket straddles a threshold.
- **Conditional documents**: Trigger rules keep unapplicable/unconfirmed conditional documents out of `missing_document_ids`.
- **Expired windows**: `GOA-CMS-DISABILITY-001` (`end=2026-12-15` < `2026-12-17`) returns `status="closed"`, `expired=True`, `is_available=False`.
- **Answer recomputation**: Changing `EBC` -> `SC` -> `EBC` via `Edit` immediately updates candidate counts and scheme cards.
- **No false guarantees**: Pending/unruled records display `Official review needed` and `Pending guideline verification`.

---

## 4. Security, Production & Automated Checks

| Check | Outcome | Details |
| --- | --- | --- |
| Backend Tests (`pytest -q`) | **PASS (`186 / 186`)** | Includes 5 real-data integration & Phase 2/3 regression tests |
| Frontend Unit Tests (`node --test frontend/tests/*.test.ts`) | **PASS (`9 / 9`)** | Request ordering, privacy scrubbing, session history, `.gov.in`/`.nic.in` link validation |
| Frontend Typecheck (`tsc --noEmit`) | **PASS** | `0` errors |
| Production Build (`next build --webpack`) | **PASS** | Built optimized production bundle |
| Python Lint (`ruff check --select F,E4,E7,E9`) | **PASS** | `0` errors across all modified backend modules |
| Security Audit | **PASS** | `BHARATGEN_API_KEY` absent from `frontend/` and `.next/static/`; `laabh-data/` `33/33` SHA-256 unchanged; non-`.gov.in`/`.nic.in`/HTTP URLs blocked from clickable `apply_url` |
| Clean Index Reuse on Restart | **PASS** | Backend & frontend restarted cleanly on `127.0.0.1:8000` and `127.0.0.1:3000` reusing `backend/indexes/real/local/` |
| Browser E2E Verification | **PASS** | `0` console errors, `0` failed HTTP requests (`>= 400`), desktop (`1440x900`) & mobile (`390x844`) verified |

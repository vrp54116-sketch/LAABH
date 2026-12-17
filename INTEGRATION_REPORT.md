# LAABH Real-Data Integration Report

Generated: 2026-12-17  
Active Configuration: `LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`  
Rollback Checkpoint: Git commit `6ef6fda` (tag `pre-integration-baseline`)

---

## 1. Actual Database Statistics (`laabh-data/`)

### Release & Packaging Inspection
- **Packaged Release Path**: `laabh-data/releases/laabh-v1-2026-12-17-r1/laabh-data/` (nested under `laabh-data/releases/laabh-v1-2026-12-17-r1/`; no top-level `laabh-data/runtime/` directory was present).
- **Checksum Verification**: `laabh-data/releases/laabh-v1-2026-12-17-r1/laabh-data/SHA256SUMS` — **33 / 33** files matched SHA-256 checksums before and after integration (`laabh-data/` kept strictly read-only).
- **Release Runtime Status**: `manifest.json` reports `status: "incomplete_diagnostic"` (`verified_schemes: 0`, `canonical_pending: 47`). Consequently, `laabh-data/releases/laabh-v1-2026-12-17-r1/laabh-data/runtime/` and `laabh-data/releases/v1_candidate/runtime/` contain `0` schemes (`[]`), `0` rules (`[]`), `0` questions (`[]`), `0` checklists (`[]`), and `0` evidence/retrieval rows.
- **Actual Collected Dataset Location**: `laabh-data/staging/canonical.json`, `laabh-data/eligibility/rules.json`, `laabh-data/questions/question-bank.json`, `laabh-data/documents/checklists.json`, `laabh-data/multilingual/entries.jsonl`, `laabh-data/sources/registry.csv`, `laabh-data/sources/evidence.jsonl`, and `laabh-data/scripts/build_*.py`.

### Verified vs. Pending Scheme Counts
- **Verified Schemes (`review_status: "verified"`)**: **0**
- **Collected Canonical Schemes (`review_status: "pending"`)**: **47** (no `TEST-` IDs, all sorted lexicographically by `scheme_id`, all UTF-8 valid)
  - **Central Schemes (`level: "central"`)**: **7** (`CENT-MHA-PMSC-CAPF-001`, `CENT-NSP-PMUSP-JKL-001`, `CENT-NSP-PRAGATI-001`, `CENT-NSP-SAKSHAM-001`, `CENT-PMKISAN-001`, `CENT-PMMY-001`, and `UK-AGRI-PMKMY-001` [central PM-KMY state pointer])
    - Nationwide `IN-ALL` tagged: **5** (`CENT-MHA-PMSC-CAPF-001`, `CENT-NSP-PRAGATI-001`, `CENT-NSP-SAKSHAM-001`, `CENT-PMKISAN-001`, `CENT-PMMY-001`)
    - Regional central (`Jammu and Kashmir`, `Ladakh`): **1** (`CENT-NSP-PMUSP-JKL-001`)
    - State-pointer central (`Uttarakhand`): **1** (`UK-AGRI-PMKMY-001`)
  - **State Schemes (`level: "state"`)**: **38** across **22 / 28** states:
    - Andhra Pradesh (2), Assam (2), Chhattisgarh (2), Goa (2), Gujarat (1), Haryana (2), Himachal Pradesh (2), Jharkhand (1), Karnataka (2), Kerala (2), Madhya Pradesh (1), Maharashtra (2), Meghalaya (2), Nagaland (2), Punjab (1), Rajasthan (2), Tamil Nadu (2), Telangana (2), Tripura (1), Uttar Pradesh (1), Uttarakhand (1), West Bengal (3).
    - **States with 0 state-level schemes (6 / 28)**: Arunachal Pradesh, Bihar, Manipur, Mizoram, Odisha, Sikkim.
  - **Union Territory Schemes (`level: "ut"`)**: **2** across **2 / 8** UTs:
    - Dadra and Nagar Haveli and Daman and Diu (1: `UT-DH-SVY-001`), Puducherry (1: `UT-PY-PMAJAY-001`).
    - **UTs with 0 UT-level schemes (6 / 8)**: Andaman and Nicobar Islands, Chandigarh, Delhi, Jammu and Kashmir, Ladakh, Lakshadweep (note `CENT-NSP-PMUSP-JKL-001` covers Jammu and Kashmir and Ladakh at central level).
- **Separate Pilot File (`laabh-data/releases/pilot/schemes.json`)**: 5 `MH-DBT-*` homepage-only `pending` records (unverified amounts/eligibility; not merged into the 47 canonical schemes).

### Incomplete Records & Linked Artifacts
- **Schemes with open `issues`**: **46 / 47** (`CENT-PMKISAN-001` has `issues: []`, `review_status: "pending"`).
- **Schemes missing verified `amount_inr` (all `benefits` null or missing)**: **33 / 47**.
- **Application `window.status` breakdown**: `open`: **37**, `unknown`: **10**, `closed`: **0**.
- **Eligibility Rules (`laabh-data/eligibility/rules.json`)**: **3** rules covering **3** schemes (`MH-DTE-RAJARSHI-001`, `AS-ORUNODOI-001`, `CG-PMS-001`).
- **Question Bank (`laabh-data/questions/question-bank.json`)**: **3** source questions (`expense_type`, `Q-STATE-001` on `permanent_residence`, `Q-INCOME-001` on `family_annual_income`), plus **2** normalized questions added for dangling rule references (`Q-CAT-001` on `social_category`, `Q-GENDER-001` on `applicant_gender`).
- **Document Checklists (`laabh-data/documents/checklists.json`)**: **5** items covering **2** schemes (`MH-DTE-RAJARSHI-001` [3], `MH-DTE-PANJBARAO-001` [2]).
- **Languages & Multilingual Retrieval**:
  - `question-bank.json`: `en`, `hi`, `hi-Latn` on all questions/options.
  - `multilingual/retrieval.jsonl`: **0** records (2 bytes); `multilingual/entries.jsonl`: **4** records (`en`: 1, `mr`: 1, `hi`: 1, `hi-Latn`: 1).
  - `canonical.json`: Devanagari text present in 2 Rajasthan schemes (`RJ-SCHOLARSHIP-CMHES-001`, `RJ-SCHOLARSHIP-PMS-001`).
- **Sources & Evidence**:
  - `sources/registry.csv`: **30** rows originally present; **25** scheme/evidence `source_id`s missing from `registry.csv` (recovered read-only from `laabh-data/scripts/build_*.py`, `evidence.jsonl`, and `canonical.json` into `generated/real-runtime/sources/registry.csv`, yielding **52** total sources after normalization).
  - `sources/evidence.jsonl`: **188** lines (**157** unique `evidence_id`s; **31** duplicate IDs from collector re-runs; **14** portal-level rows with empty `scheme_id: ""`; **6** `-AMT` rows missing `"field"`; **1** row `EVID-MH-PANJBARAO-AMT` missing `"locator"`). After filtering to the 47 canonical schemes and deduplicating, **79** canonical evidence rows are active in `generated/real-runtime/sources/evidence.jsonl`.

---

## 2. Files Connected

### Read-Only Source Data (`laabh-data/`, unmodified)
- `laabh-data/staging/canonical.json`
- `laabh-data/eligibility/rules.json`
- `laabh-data/questions/question-bank.json`
- `laabh-data/documents/checklists.json`
- `laabh-data/sources/registry.csv`
- `laabh-data/sources/evidence.jsonl`
- `laabh-data/multilingual/entries.jsonl`
- `laabh-data/scripts/build_*.py` (read-only source metadata recovery for missing `registry.csv` rows)

### Generated Normalized Runtime & Search Index (isolated from `laabh-data/`)
- `generated/real-runtime/schemes.json` (47 schemes, `review_status: "pending"`)
- `generated/real-runtime/eligibility/rules.json` (3 rules)
- `generated/real-runtime/questions/question-bank.json` (5 questions)
- `generated/real-runtime/documents/checklists.json` (5 checklist items)
- `generated/real-runtime/sources/registry.csv` (52 sources)
- `generated/real-runtime/sources/evidence.jsonl` (79 evidence rows)
- `generated/real-runtime/multilingual/retrieval.jsonl` (4 multilingual entries)
- `backend/indexes/real/local/` (`manifest.json`, `passages.json`, `vectors.npy`, `vocab.json`, `idf.npy` — **156 passages**, **47 schemes**, **678 dimensions**, fingerprint `ac0ce7e412b6...`)

### Application Code Connected
- `backend/app/catalogue/models.py`
- `backend/app/catalogue/adapters.py`
- `backend/app/catalogue/real_normalizer.py`
- `backend/app/runtime_contract.py`
- `backend/app/eligibility/evaluator.py`
- `backend/app/guided_search/selector.py`
- `backend/app/guided_search/engine.py`
- `backend/app/guided_search/expense_parser.py`
- `backend/app/guided_search/retrieval.py`
- `backend/app/search.py`
- `backend/app/search_flow.py`
- `backend/app/api_models.py`
- `backend/app/api_routes.py`
- `backend/app/text_norm.py`
- `backend/.env` (`LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`; existing credentials untouched)
- `frontend/components/GuidedSearch.tsx`
- `frontend/components/DocumentsChecklist.tsx`
- `frontend/locales/en.ts`, `frontend/locales/hi.json`, `frontend/locales/hi-Latn.json`
- `backend/tests/test_real_integration.py`

---

## 3. Compatibility Changes

1. **Read-Only Real Normalizer (`backend/app/catalogue/real_normalizer.py`)**:
   - Reads `laabh-data/` read-only and writes normalized runtime files to `generated/real-runtime/` without touching `laabh-data/`.
   - Preserves `review_status: "pending"` on all 47 schemes (never fabricates `verified`).
   - Normalizes `checked_at` ISO datetimes to `YYYY-MM-DD` for Draft 2020-12 `date` schema validation and populates `rule_ids` / `documents` back-links from `rules.json` and `checklists.json`.
   - Recovers 25 missing `source_id` registry entries strictly from `laabh-data/scripts/build_*.py`, `evidence.jsonl`, and `canonical.json`.
   - Deduplicates `evidence.jsonl` (31 repeated lines removed), excludes unlinked `scheme_id: ""` / raw `MH-DBT-*` scrape rows, backfills missing `"field"` (`benefit_amount`) and `"locator"` on 6 `-AMT` rows, and resolves dangling `EV-MH-DTE-001` / `EV-MH-DTE-002` aliases to `EVID-MH-RAJARSHI-*` and `EVID-MH-PANJBARAO-*`.
   - Normalizes checklist `requirement` (`"required"` -> `"mandatory"`, `"alternative"` -> `"conditional"`).
   - Adds `Q-CAT-001` (`social_category`) and `Q-GENDER-001` (`applicant_gender`) referenced by `rules.json`, expands `Q-STATE-001` (`permanent_residence`) across all covered jurisdictions, and exports the 4 multilingual entries from `entries.jsonl`.
2. **Catalogue Loader & Models (`models.py`, `adapters.py`, `runtime_contract.py`)**:
   - Added `ReviewStatus.PENDING = "pending"` (`SAMPLE` remains isolated to sample mode; `REAL` rejects `SAMPLE` and `TEST-` IDs).
   - Updated `load_runtime_data` in `REAL` mode to use `laabh-data/runtime` when present, else `generated/real-runtime`, and still fail loudly (`CatalogueLoadError`) if neither exists (never falling back to sample fixtures).
   - Updated `_optional_date` to accept ISO 8601 datetimes as well as `YYYY-MM-DD`.
   - Kept strict `IN-ALL` jurisdiction evidence validation for `verified` and `sample` records while allowing `pending` records without fabricating missing evidence.
   - Added `--allow-pending` flag to `app.runtime_contract`.
3. **Eligibility, Guided Search & Search Compatibility (`evaluator.py`, `selector.py`, `engine.py`, `expense_parser.py`, `retrieval.py`, `search.py`, `search_flow.py`, `api_models.py`, `api_routes.py`, `text_norm.py`)**:
   - Added `"annual"` to `RECOGNIZED_PERIODS` (equivalent to `"year"`) and `"permanent_residence"` to `RESIDENCE_FIELDS` / `_DOMICILE_RULE_FIELDS`.
   - Added `family_annual_income` (`under_100000`, `100001_to_800000`, `above_800000`) interval mappings, `permanent_residence`, `social_category`, and `applicant_gender` question matching/synonyms, `ACCOMMODATION_PROOF` hostel-doc detection, and state hints across covered Indian states/UTs.
   - Fixed `ReadinessRequest.path` (`Literal["fresh", "renewal"]`) in `api_models.py` so JSON payloads with `"path": "fresh"` from the frontend do not fail Pydantic `strict=True` enum validation.
   - Added common English function stopwords (`i`, `do`, `how`, `what`, etc.) in `text_norm.py` so out-of-scope queries like `"How do I repair a telescope?"` do not spuriously match `"Group I"` in `TS-EPASS-MTF-001`.
4. **Frontend UI (`GuidedSearch.tsx`, `DocumentsChecklist.tsx`, `locales/{en.ts,hi.json,hi-Latn.json}`)**:
   - Added localized `fieldLabels` for `permanent_residence`, `family_annual_income`, `social_category`, and `applicant_gender`.
   - Added explicit `pendingRecord` / `pendingNotice` messaging on scheme cards with `review_status === "pending"` while preserving clickable official `https://*.gov.in` / `https://*.nic.in` application and evidence links.
   - Replaced `"Fictional sample prompts"` / `"Outside the sample catalogue"` UI headings with `"Example searches"` / `"Outside the catalogue"` when `data_mode !== "sample"`.
   - Supported `ACCOMMODATION_PROOF` group labels and `required`/`alternative` document tags in `DocumentsChecklist.tsx`.

---

## 4. Successful Tests

| Check | Result | Scope & Observations |
| --- | --- | --- |
| `python -m app.runtime_contract --release --allow-pending .../generated/real-runtime` | Passed | 0 schema or cross-file referential integrity errors across all 7 normalized files. |
| `python -m app.build_index` (`real`, `local`) | Passed | Built `backend/indexes/real/local`: **47 schemes**, **156 passages**, **678 dimensions**, fingerprint `ac0ce7e412b6`. |
| `python -m app.build_index --data-mode sample --search-mode local` | Passed | Built `backend/indexes/sample/local`: **12 schemes**, **85 passages**, **285 dimensions**, fingerprint `ef28e7e8c771`. |
| `uv --directory backend run --locked pytest -v tests/test_real_integration.py` | **4 / 4 Passed** | Verified real counts (47 schemes, 0 `TEST-` IDs, `pending` status), 6 real records (`MH-DTE-RAJARSHI-001`, `MH-DTE-PANJBARAO-001`, `AS-ORUNODOI-001`, `CG-PMS-001`, `CENT-PMKISAN-001`, `UT-PY-PMAJAY-001`) with rules/docs/evidence/sources/readiness, Hindi Devanagari search (`महतारी वंदन योजना` -> `CG-WCD-MVY-001`), empty results (`How do I repair a telescope?` -> `no_match`), broken FK rejection, missing optional fields tolerance, invalid date rejection, `sample` status rejection, and no fallback to fixtures. |
| `uv --directory backend run --locked pytest -q` | **183 / 183 Passed** | Full backend suite (179 baseline + 4 real integration tests). |
| `node --test frontend/tests/*.test.ts` | **9 / 9 Passed** | Frontend API, state machine, and session history tests. |
| `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run typecheck` | Passed | `next typegen && tsc --noEmit` succeeded with 0 errors. |
| `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build` | Passed | Production Next.js Webpack build succeeded. |
| Live Browser E2E (`http://127.0.0.1:3000/`) | Passed | Verified `Official data` + `Local keyword retrieval`, guided clarification (`Mujhe college ki fees bharne mein dikkat ho rahi hai` -> `Tuition / exam fees` -> `Maharashtra` -> `EBC` -> `Up to Rs 1,00,000`), 8 real scheme cards rendered, `MH-DTE-RAJARSHI-001` details (pending notice, summary, benefits, 3 `Met` eligibility conditions, `https://dte.maharashtra.gov.in/...` evidence link, 2 mandatory docs, `https://mahadbt.maharashtra.gov.in/` apply link), and `"How do I repair a telescope?"` -> `No matching schemes`. |
| Live HTTP Proxy Check (`127.0.0.1:3000/api/*`) | Passed | `/api/health` (`real`, `local`, `catalogue_ready: true`, `search_ready: true`), `/api/search/meta` (`scheme_count: 47`), `/api/schemes/CENT-PMKISAN-001`, and `/api/schemes/AS-ORUNODOI-001/evaluation` all returned HTTP 200 with real data. |

---

## 5. Failed Checks (Expected Strict Release Checks)

- `uv --directory backend run --locked python -m app.runtime_contract --release /Users/vanshpatel/Desktop/laabh/generated/real-runtime` (without `--allow-pending`): **Exited 1** (expected). Reports `review_status must be 'verified'` on all 47 schemes and `IN-ALL requires jurisdictions evidence` on the 5 `IN-ALL` central schemes. This accurately reflects the upstream `incomplete_diagnostic` data state.
- `uv --directory backend run --locked python -m app.check_embedding`: Not run / Param 2 live embedding remains unconfigured (`BHARATGEN_EMBEDDING_URL` and `BHARATGEN_MODEL_ID` unset).

---

## 6. Missing Data & Remaining Blockers

1. **Unverified Scheme Status (0 / 47 Verified)**: All 47 canonical schemes in `laabh-data` carry `review_status: "pending"` with `46` having unresolved guideline/PDF `issues` and `33` missing numeric `amount_inr` benefit values.
2. **Sparse Eligibility Rules & Checklists**: Only **3** schemes have structured eligibility rules (`MH-DTE-RAJARSHI-001`, `AS-ORUNODOI-001`, `CG-PMS-001`) and only **2** have document checklists (`MH-DTE-RAJARSHI-001`, `MH-DTE-PANJBARAO-001`). The remaining 44 schemes fall back to `manual_review` until guideline PDFs are parsed.
3. **Geographic Gaps**: **6 states** (Arunachal Pradesh, Bihar, Manipur, Mizoram, Odisha, Sikkim) and **6 UTs** (Andaman and Nicobar Islands, Chandigarh, Delhi, Jammu and Kashmir, Ladakh, Lakshadweep) have `0` state/UT-level schemes due to upstream portal timeouts, DNS failures, SSL blocks, or JS-only shells documented in `laabh-data/reports/coverage.csv`.
4. **Missing `IN-ALL` Jurisdiction Evidence**: The 5 `IN-ALL` central schemes lack a `field: "jurisdictions"` evidence row in `laabh-data/sources/evidence.jsonl`.
5. **Limited Multilingual Coverage**: Only 3 schemes (`MH-DTE-RAJARSHI-001`, `CG-WCD-MVY-001`, plus 2 Rajasthan Devanagari titles) have explicit non-English retrieval text (`entries.jsonl` has 4 entries).
6. **Non-HTTPS / Non-`.gov.in`/`.nic.in` Apply URLs (4 schemes)**: `CENT-PMMY-001` (`https://www.mudra.org.in/`), `HP-ESOMSA-OAP-001` / `HP-ESOMSA-WIDOW-001` (`http://esomsa.hp.gov.in/...`), and `KL-EGRANTZ-KPCR-001` (`http://www.egrantz.kerala.gov.in`) do not satisfy the app's strict `https://*.gov.in` / `https://*.nic.in` clickable link policy (`apply_url` is set to `None` in normalized API output while source facts remain visible).
7. **Param 2 Embeddings**: `BHARATGEN_EMBEDDING_URL` and `BHARATGEN_MODEL_ID` are unset; search runs in `LAABH_SEARCH_MODE=local`.

---

## 7. Commands to Reproduce Results

Run from `/Users/vanshpatel/Desktop/laabh`:

```sh
# 1. Regenerate isolated normalized real runtime from read-only laabh-data/
uv --directory backend run --locked python -m app.catalogue.real_normalizer

# 2. Validate configuration and normalized runtime contract (allowing pending records)
uv --directory backend run --locked python -m app.check_config
uv --directory backend run --locked python -m app.runtime_contract --release --allow-pending "$(pwd)/generated/real-runtime"

# 3. Build local keyword search index for real mode
LAABH_DATA_MODE=real LAABH_SEARCH_MODE=local uv --directory backend run --locked python -m app.build_index

# 4. Run backend and frontend test suites + production build
uv --directory backend run --locked pytest -q
node --test frontend/tests/*.test.ts
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run typecheck
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build

# 5. Start backend and frontend services in real + local mode
LAABH_DATA_MODE=real LAABH_SEARCH_MODE=local uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
NEXT_TELEMETRY_DISABLED=1 LAABH_BACKEND_URL=http://127.0.0.1:8000 npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3000
```

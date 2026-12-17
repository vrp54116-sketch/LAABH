# LAABH

**LAABH** is a multilingual, deterministic guided-search and eligibility tool for Indian government welfare and education schemes. It helps citizens describe their need in **English**, **हिन्दी (Devanagari)**, or **Hinglish**, clarifies ambiguous intent step by step without guessing unconfirmed facts, excludes confirmed-ineligible schemes, and presents source-backed evidence, document checklists, and official `.gov.in` / `.nic.in` application links.

See [START_HERE.md](START_HERE.md) for one-command local launch, [FINAL_QA_REPORT.md](FINAL_QA_REPORT.md) for end-to-end QA results, [EVALUATION.md](EVALUATION.md) for measured search metrics, and [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for a 3-minute live walkthrough.

---

## Architecture

| Layer | Path | Responsibility |
| --- | --- | --- |
| **Frontend UI** | `frontend/` | Next.js 16 (App Router, React 19, TypeScript, Tailwind CSS v4) Kilo-inspired dark workspace, guided clarification flow, document checklist, action summary, and same-origin `/api/*` proxy rewrites. |
| **Backend API** | `backend/app/` | FastAPI service (`main.py`, `api_routes.py`, `search_flow.py`), deterministic guided search (`guided_search/`), 3-valued Kleene eligibility & readiness engine (`eligibility/evaluator.py`), and shared search engine (`search.py`). |
| **Search Indexes** | `backend/indexes/` | Isolated NumPy TF-IDF + cross-script concept indexes per `(data_mode, search_mode)`. |
| **Read-Only Source Data** | `laabh-data/` | Transferred government scheme collection (kept strictly read-only, SHA-256 verified). |
| **Normalized Runtime** | `generated/real-runtime/` | LAABH v1 normalized runtime generated read-only from `laabh-data/` via `app.catalogue.real_normalizer`. |
| **Sample Fixtures** | `fixtures/runtime/` | Isolated synthetic 12-scheme catalogue (`TEST-*`) used only when `LAABH_DATA_MODE=sample`. |

---

## Supported Languages & Dataset Statistics

- **Supported UI & Query Languages**: English (`en`), Hindi Devanagari (`hi`), and Hinglish (`hi-Latn`).
- **Active Government Database (`LAABH_DATA_MODE=real`)**:
  - **47 canonical schemes** (all `review_status: "pending"`, `0` `verified`, `0` fixture `TEST-` IDs):
    - **7 Central schemes** (`5` `IN-ALL`, `1` `Jammu and Kashmir` / `Ladakh`, `1` `Uttarakhand` central pointer)
    - **38 State schemes** covering **22 / 28 states** (6 states have 0 state-level schemes: Arunachal Pradesh, Bihar, Manipur, Mizoram, Odisha, Sikkim)
    - **2 Union Territory schemes** covering **2 / 8 UTs** (Dadra and Nagar Haveli and Daman and Diu; Puducherry)
  - **3 structured eligibility rules** (`MH-DTE-RAJARSHI-001`, `AS-ORUNODOI-001`, `CG-PMS-001`)
  - **5 guided questions** (`expense_type`, `permanent_residence`, `family_annual_income`, `social_category`, `applicant_gender`)
  - **5 document checklist items** across **2 schemes** (`MH-DTE-RAJARSHI-001`, `MH-DTE-PANJBARAO-001`)
  - **52 source registry entries** and **79 deduplicated official evidence rows**
  - **Application windows**: `37` `open` (`2` Goa schemes with `end: 2026-12-15` dynamically flagged as closed/expired as of `2026-12-17`), `10` `unknown`

---

## Search Algorithm & AI Model Usage

### Search Algorithm (`LAABH_SEARCH_MODE=local`)
1. **Multilingual Tokenization & Cross-Script Expansion (`text_norm.py`)**: NFKC normalization, English singularization, domain-safe conversational stopword filtering (English, Hinglish, Devanagari), and deterministic cross-script concept mapping (`c_education`, `c_tuition`, `c_hostel`, `c_housing`, `c_farmer`, `c_business`, `c_women`, `c_pension`, `c_poverty`, `c_sc_st_obc`, plus all covered state names across scripts).
2. **TF-IDF Cosine Retrieval with OOV Coverage Scaling (`indexing.py`, `search.py`)**: Indexes `238` approved passages across `47` schemes (`715` dimensions), collapses passages per scheme, and scales cosine similarity by in-vocabulary query coverage (`DEFAULT_LOCAL_MIN_SIMILARITY=0.11`) so out-of-scope queries mixing a single common token with unknown nouns return an honest `no_match`.
3. **Deterministic Guided Clarification & Jurisdiction/Rule Engine (`guided_search/engine.py`)**:
   - Parses expense intent (`tuition`, `living`, `both`, `ambiguous`, `unsure`) while distinguishing financial inability (`"afford nahi kar sakta"`) from hostel rejection (`"hostel nahi chahiye"`).
   - Separates domicile (`"Rajasthan se hoon"`) from place of study (`"Maharashtra mein padh raha hoon"`).
   - Excludes confirmed-ineligible schemes via 3-valued rule logic and `scheme.jurisdictions` checks without disqualifying citizens for missing/skipped facts.

### AI Models & Every Model Call
**BharatGen Param 2 Embedding is the sole permitted AI model in LAABH.** No LLMs, generative answers, external translation models, speech-to-text models, or learned rerankers exist anywhere in the codebase.

In the active `LAABH_SEARCH_MODE=local` mode, **zero external model calls are made**. `LAABH_SEARCH_MODE=param2` remains intentionally gated (`category=missing_configuration`, exit `1` on `python -m app.check_embedding`) because `BHARATGEN_EMBEDDING_URL`, `BHARATGEN_MODEL_ID`, and the wire protocol in [docs/provider-spec.md](docs/provider-spec.md) are not yet configured (`BHARATGEN_API_KEY` is stored server-side only in `backend/.env` and never sent to the browser).

| Path | When it calls Param 2 (only in `param2` mode) | Text sent |
| --- | --- | --- |
| `python -m app.check_embedding` | Once per manual diagnostic | `"A blue square."` (`query`) |
| `python -m app.build_index` | Batches of uncached passages | Approved scheme passages (`document`, PII-scrubbed) |
| `POST /api/search` | Query cache miss (`QueryEmbeddingCache`) | Trimmed search query (`query`) |
| `python -m app.evaluation predict` | Once per case in `--mode param2` | Evaluation query (`query`) |
| `/api/schemes/{id}/evaluation` & `/readiness` | Never | Deterministic local rules only |

---

## Setup & Verification Commands

```sh
# 1. Start both services with one script
./start_laabh.sh

# 2. Validate config and normalized data contract
uv --directory backend run --locked python -m app.check_config
uv --directory backend run --locked python -m app.runtime_contract --release --allow-pending "$(pwd)/generated/real-runtime"

# 3. Run backend & frontend tests + production build
uv --directory backend run --locked pytest -q
node --test frontend/tests/*.test.ts
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run typecheck
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build
```

## Known Limitations

- **Pending Upstream Verification**: All `47` canonical schemes in `laabh-data/` carry `review_status: "pending"` (`0` verified); `44` schemes lack machine-evaluable rules in `rules.json` and `45` lack structured checklists in `checklists.json`, so they surface as `Official review needed` with official evidence links.
- **Geographic & Domain Coverage**: `6` states and `6` UTs have `0` state/UT-level schemes in `laabh-data/`, and there are currently no general medical treatment or unemployment/skill-training schemes in the 47-scheme database (such queries return an honest `no_match`).
- **BharatGen Param 2 Connectivity**: Live semantic search (`LAABH_SEARCH_MODE=param2`) is unverified until `BHARATGEN_EMBEDDING_URL`, `BHARATGEN_MODEL_ID`, and [docs/provider-spec.md](docs/provider-spec.md) are provided.

---

## AI Model Usage & Competition Compliance

LAABH uses **BharatGen Param 2 Embedding** as the **only** external AI model in the entire application. There are **no** other LLMs, chatbot engines, OCR models, translation APIs, or additional AI keys anywhere in the backend or frontend.

### Every Model Call Site

| Call Site | Function / Symbol | Role | Trigger |
| --- | --- | --- | --- |
| `backend/app/param2.py` | `configured_embedder()`, `Param2Adapter.embed()` | Generates query or passage embeddings via the official BharatGen Param 2 Embedding API (`LAABH_SEARCH_MODE=param2` only; gated with `MISSING_CONFIGURATION` until `BHARATGEN_EMBEDDING_URL`, `BHARATGEN_MODEL_ID`, and `docs/provider-spec.md` are supplied). | Index build & `param2` search |
| `backend/app/indexing.py` | `build_index()` (`search_mode="param2"`) | Embeds approved scheme passages (`role="document"`) in batches and persists them to `backend/indexes/<data_mode>/param2/`. | Offline index build (`python -m app.build_index`) |
| `backend/app/search.py` | `SchemeSearchEngine.search()` | Embeds the user's search query (`role="query"`) when `search_mode="param2"` and compares via cosine similarity against the `param2` index. | `POST /api/search` in `param2` mode |
| `backend/app/query_cache.py` | `QueryEmbeddingCache.for_session()` | Wraps `Param2Adapter` to deduplicate identical query embedding calls within a session. | `POST /api/search` in `param2` mode |
| `backend/app/check_embedding.py` | `main()` | Runs a single connectivity check (`"A blue square."`, `role="query"`) without exposing credentials. | Manual CLI (`python -m app.check_embedding`) |

All other intelligence in LAABH is 100% deterministic and local:
- **Adaptive Clarification & Eligibility**: Deterministic rule evaluation (`backend/app/eligibility/evaluator.py`), expense-intent parsing (`backend/app/guided_search/expense_parser.py`), and domain question selection (`backend/app/guided_search/adaptive.py`).
- **Structured Answers & Multilingual UI**: Prewritten `en` / `hi` / `hi-Latn` templates (`frontend/components/StructuredAnswerView.tsx`, `frontend/locales/*.json`) populated strictly with verified catalogue fields.
- **File Attachments**: 100% browser-local parsing for `.txt`, `.docx`, and text-based `.pdf` (`frontend/lib/documentParser.ts`), with manual document selection for scanned PDFs and zero external AI/OCR calls.

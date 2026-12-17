# LAABH Search Integration Report

Generated: 2026-12-17  
Active Configuration: `LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`  
Semantic Search Status: **Unavailable (blocked on missing BharatGen Param 2 endpoint/protocol configuration)**

---

## 1. Phase 1 — BharatGen Param 2 API Configuration & Connectivity

### Configuration Diagnostic (`python -m app.check_config`)
- `env_file_present`: `true` (`backend/.env` exists; secrets never printed or opened)
- `bharatgen_api_key_set`: `true`
- `bharatgen_embedding_url_set`: `false` (missing)
- `bharatgen_model_id_set`: `false` (missing)
- `bharatgen_configured`: `false`
- `modes`: `data_mode="real"`, `search_mode="local"`
- `missing_fields`: `["BHARATGEN_EMBEDDING_URL", "BHARATGEN_MODEL_ID"]`

### Embedding Connectivity Check (`python -m app.check_embedding`)
- **Result**: `untested elapsed_ms=0.0 dimension=0 category=missing_configuration` (exit code `1`)
- **Live Requests Sent**: `0`
- **Exact Blockers**:
  1. `BHARATGEN_EMBEDDING_URL` and `BHARATGEN_MODEL_ID` are unset in `backend/.env` / process environment.
  2. `docs/provider-spec.md` has all official protocol fields marked `unknown` (HTTPS host, endpoint path, HTTP method, authorization header format, request/response JSON schema, query/document role encoding, and batch/rate limits).
  3. `backend/app/param2.py` (`configured_embedder()` and `Param2Adapter.embed()`) is intentionally gated with `EmbeddingError(Category.MISSING_CONFIGURATION)` until the official specification is supplied.

Per competition and safety rules, no endpoint, authentication header, model identifier, or response structure was guessed, and `LAABH_SEARCH_MODE=local` is preserved rather than silently falling back from `param2` to keyword search.

---

## 2. Phase 2 — Real Database Indexing & Workload Estimate

### Approved Passage Extraction (`backend/app/indexing.py`)
`extract_approved_passages()` was extended to extract approved searchable passages from:
- `name` (`scheme.name`)
- `alias` (`scheme.aliases`)
- `problem_description` (`scheme.summary`)
- `benefit` (`_format_benefit_text(scheme)`)
- `category` (`scheme.categories`)
- `need` (`scheme.needs`)
- `retrieval` (`catalogue.list_retrieval_entries(scheme_id=scheme.id)`)

Excluded: evaluation answers (`evaluation/`), internal reports/issues, URLs, personal/contact patterns (scrubbed via `_sanitize_text`), and development fixtures (`fixtures/`).

### Index Build Results
- **Real Local Index (`backend/indexes/real/local/`)**:
  - `data_mode=real`, `search_mode=local`, `label='local keyword search'`, `model=local-keyword-v1`
  - `text_version=laabh-passage-v1`, `dimensions=685`, `passages=238`, `schemes=47`
  - `data_fingerprint`: `ac0ce7e412b6b5d5bdffd170a604ccb6b94349bf548cb152e85700009aa1976a`
- **Sample Local Index (`backend/indexes/sample/local/`)**:
  - `data_mode=sample`, `search_mode=local`, `model=local-keyword-v1`
  - `dimensions=290`, `passages=109`, `schemes=12`, `fingerprint=ef28e7e8c771...`
  - Strictly isolated from `backend/indexes/real/`.
- **Real Param 2 Workload Estimate (`python -m app.build_index --data-mode real --search-mode param2 --estimate-only --json`)**:
  - `total_passages`: `238`
  - `cached_passages`: `0`
  - `uncached_passages`: `238`
  - `unique_uncached_texts`: `193`
  - `total_chars_to_embed`: `19,882`
  - `planned_batches` (at `max_batch_size=1`): `193` (`estimated_requests=193`)

---

## 3. Phase 3 — Intelligent Retrieval & Clarification Verification

### Guided Clarification Journey (`Mujhe college ki fees bharne mein dikkat ho rahi hai.`)
Verified via FastAPI `TestClient` against the real 47-scheme database (`tests/test_real_integration.py`):
1. **Initial Query (`locale="hi-Latn"`)**: `action="clarify"`, `candidate_count=10`, `question.field="expense_type"`, localized choices:
   - `tuition`: `Tuition / exam fees`
   - `living`: `Hostel / mess / rehna`
   - `both`: `Dono (tuition aur hostel)`
   - `unsure`: `Pata nahi`
   - `view_results`: `Abhi results dekhein`
2. **Choose `tuition`**: `action="clarify"`, `candidate_count=8`, next question `permanent_residence`.
3. **Choose `Maharashtra`**: `action="clarify"`, `candidate_count=8`, next question `social_category` (`SC`, `ST`, `OBC`, `EBC`, `EWS`, `SEBC`, `General`, `unsure`, `view_results`).
4. **Edit `expense_type` from `tuition` to `both` without restarting**: `confirmed_answers` retains both `expense_type="both"` and `permanent_residence="Maharashtra"` (`candidate_count=10`).
5. **Complete answers (`tuition`, `Maharashtra`, `EBC`, `under_100000`)**: returns `MH-DTE-RAJARSHI-001` (`action="manual_review"` due to `review_status="pending"` on real records).

### Measured Search Latency (`LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`, warm `TestClient`)
| Query | Locale | Action | Candidates | Latency (ms) |
| --- | --- | --- | ---: | ---: |
| `Mujhe college ki fees bharne mein dikkat ho rahi hai.` | `hi-Latn` | `clarify` | 10 | 6.09 |
| `Rajarshi Shahu scholarship Maharashtra` | `en` | `clarify` | 7 | 4.82 |
| `महतारी वंदन योजना` | `hi` | `clarify` | 4 | 3.92 |
| `farmer income support PM KISAN` | `en` | `manual_review` | 10 | 4.06 |
| `How do I repair a telescope?` | `en` | `no_match` | 0 | 2.33 |

---

## 4. Phase 4 — Failure Modes, Tests & Remaining Issues

### Verified Failure Modes & Edge Cases
- **Missing Index**: `GET /api/health` reports `search_ready: false`; `POST /api/search` returns `action="unavailable"` with `warnings=["index_missing"]` (no silent fallback).
- **Param 2 Authentication Failure (mocked `AUTHORIZATION_FAILURE`)**: `POST /api/search` returns `action="unavailable"` with `warnings=["authorization_failure"]` in `param2` mode (no silent fallback to keyword search).
- **Param 2 Timeout / Slow Response (mocked `TIMEOUT`)**: `POST /api/search` returns `action="unavailable"` with `warnings=["timeout"]`.
- **Duplicate Requests**: `QueryEmbeddingCache` reuses the cached query vector across revisions in the same session (`embed()` called once across 2 requests).
- **Empty Search Results**: `"How do I repair a telescope?"` returns `action="no_match"`, `candidate_count=0`, `results=[]`.
- **Malformed Input**: Invalid answer option and blank query both return HTTP `422`.

### Verification Summary
- `uv --directory backend run --locked python -m app.check_config`: Passed (flagged missing `BHARATGEN_EMBEDDING_URL` and `BHARATGEN_MODEL_ID`).
- `uv --directory backend run --locked python -m app.check_embedding`: Exited `1` (`untested`, `category=missing_configuration`).
- `uv --directory backend run --locked python -m app.runtime_contract --release --allow-pending "$(pwd)/generated/real-runtime"`: Passed.
- `uv --directory backend run --locked pytest -q`: **185 passed, 0 failed**.
- `node --test frontend/tests/*.test.ts`: **9 passed, 0 failed**.
- `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run typecheck`: Passed.
- `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build`: Passed.

### Remaining Issues
1. **Live BharatGen Param 2 Embedding Blocked**: Requires `BHARATGEN_EMBEDDING_URL`, `BHARATGEN_MODEL_ID`, and the official API specification in `docs/provider-spec.md` before `LAABH_SEARCH_MODE=param2` can be activated and live-indexed.
2. **Upstream Data Verification**: All 47 schemes in `generated/real-runtime/` carry `review_status="pending"` (see `INTEGRATION_REPORT.md` for details).

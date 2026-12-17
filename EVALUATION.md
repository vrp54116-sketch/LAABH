# LAABH Search Quality Evaluation

This report records the actual, unedited evaluation measurements on the transferred dataset (`laabh-data/evaluation/queries.jsonl` and `laabh-data/evaluation/answers.jsonl`) using `python -m app.evaluation predict` (generated blindly before reading `answers.jsonl`) and `python -m app.evaluation score`.

---

## 1. Run Metadata

| Field | Value |
| --- | --- |
| **Evaluation Date** | `2026-12-17` |
| **Real Catalogue** | `generated/real-runtime/` (normalized read-only from `laabh-data/`) |
| **Scheme Count & Status** | `47` canonical schemes (`review_status: "pending"`, `0` `verified`) |
| **Catalogue Fingerprint** | `ac0ce7e412b6b5d5bdffd170a604ccb6b94349bf548cb152e85700009aa1976a` |
| **Local Index Manifest** | `backend/indexes/real/local/manifest.json` (`model=local-keyword-v1`, `text_version=laabh-passage-v1`, `passages=238`, `dimensions=715`, `schemes=47`) |
| **Param 2 Semantic Mode** | `unmeasured` (`missing_configuration`: `BHARATGEN_EMBEDDING_URL` and `BHARATGEN_MODEL_ID` unset; [docs/provider-spec.md](docs/provider-spec.md) fields `unknown`) |
| **Query Set** | `laabh-data/evaluation/queries.jsonl` (**12** cases: `9` `en`, `2` `hi`, `1` `hi-Latn`; all `12` reviewed in `answers.jsonl`) |

---

## 2. Measured Evaluation Metrics (Blind Run vs. Baseline)

| Metric | Baseline (Pre-Fix Local) | Post-Fix Blind Local | Param 2 Semantic |
| --- | --- | --- | --- |
| **Attempted / Reviewed Cases** | `12 / 12` | `12 / 12` | `unmeasured` |
| **Failed Searches (`errors`)** | `2 / 12` (`EVAL-001`, `EVAL-005`: `http_422`) | **`0 / 12`** (`0.0%`) | `unmeasured` |
| **Top-3 Hit Rate** | `0 / 6` (`0.0%`) | **`3 / 6`** (`50.0%`) | `unmeasured` |
| **Clarification Accuracy** | `2 / 2` (`100.0%`) | **`2 / 2`** (`100.0%`) | `unmeasured` |
| **No-Match Accuracy** | `1 / 4` (`25.0%`) | **`2 / 4`** (`50.0%`) | `unmeasured` |
| **Known-Ineligible Pairs / Recommended Pairs** | `0 / 12` (`0.0%`) | **`0 / 11`** (`0.0%`) | `unmeasured` |
| **Cases with Known-Ineligible Recommendations** | `0 / 12` (`0.0%`) | **`0 / 12`** (`0.0%`) | `unmeasured` |
| **Average Response Latency (in-process `TestClient`)** | `4.49 ms` | **`4.96 ms`** | `unmeasured` |
| **p95 Response Latency (in-process `TestClient`)** | — | **`10.97 ms`** (min `2.06 ms`, max `10.97 ms`) | `unmeasured` |

---

## 3. Language-Wise Performance (Post-Fix Blind Local)

| Language | Cases | Errors | Top-3 Hit Rate | Clarification Accuracy | No-Match Accuracy | Known-Ineligible Cases |
| --- | ---: | ---: | --- | --- | --- | ---: |
| **English (`en`)** | `9` | `0 / 9` | `1 / 4` (`25.0%`) | `1 / 1` (`100.0%`) | `2 / 4` (`50.0%`) | `0 / 9` (`0.0%`) |
| **Hindi (`hi`)** | `2` | `0 / 2` | **`2 / 2` (`100.0%`)** | `0 / 0` (`unavailable`) | `0 / 0` (`unavailable`) | `0 / 2` (`0.0%`) |
| **Hinglish (`hi-Latn`)** | `1` | `0 / 1` | `0 / 0` (`unavailable`) | **`1 / 1` (`100.0%`)** | `0 / 0` (`unavailable`) | `0 / 1` (`0.0%`) |

---

## 4. Honest Error & Coverage Analysis

- **Top-3 Hits (`3 / 6`)**: `EVAL-001` (`MH-DTE-RAJARSHI-001` at rank #1), `EVAL-002` (`AS-ORUNODOI-001` at rank #1), and `EVAL-010` (`CG-PMS-001` at rank #1) all succeeded. The remaining 3 (`EVAL-007`, `EVAL-009`, `EVAL-011`) returned `action="clarify"` with `scheme_ids=[]` in single-turn evaluation because the engine intentionally asked for unconfirmed eligibility fields (`family_annual_income` in `EVAL-007`/`EVAL-009`; `applicant_gender` in `EVAL-011`) rather than issuing an unclarified shortlist.
- **No-Match Accuracy (`2 / 4`)**:
  - `EVAL-006` (`"How do I apply for a US student visa?"`) and `EVAL-012` (`"Flight ticket booking discount"`) both returned `no_match`.
  - `EVAL-004` (`"Student from Ladakh applying for Jammu and Kashmir domicile scholarship"`): `CENT-NSP-PMUSP-JKL-001` in `laabh-data` explicitly lists both `"Jammu and Kashmir"` and `"Ladakh"` in `jurisdictions` (the label's `JK-DOMICILE-ONLY` ID is not in the 47 canonical schemes).
  - `EVAL-005` (`family_annual_income: 900000`): `MH-DTE-RAJARSHI-001` (`<= 800,000`) was accurately excluded (`0` forbidden recommendations), while `MH-DTE-PANJBARAO-001`, `CENT-PMKISAN-001`, and `CENT-MHA-PMSC-CAPF-001` lack machine-evaluable income rules in `rules.json` and remained in `manual_review`.
- **Verified Scheme Coverage**: `0 / 47` schemes have `review_status: "verified"` (all `47` are `pending`); `3 / 47` have structured eligibility rules; `2 / 47` have document checklists.

---

## 5. Development Sample Smoke Test (`fixtures/evaluation/`)

Previously verified in `fixtures/` sample mode (`LAABH_DATA_MODE=sample`, `8` synthetic cases): `5/5` top-three hits, `2/2` clarifications, `1/1` no-match, `0/10` known-ineligible pairs, `0` errors.

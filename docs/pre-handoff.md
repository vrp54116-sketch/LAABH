# LAABH pre-handoff rehearsal

**Active mode: `LAABH_DATA_MODE=sample`, `LAABH_SEARCH_MODE=local`.** The browser shows **Sample data** and **Local keyword retrieval**. The backend uses `fixtures/runtime/` and works with `laabh-data/` absent.

## Start from the project root

Install dependencies once using the checked-in lockfiles. Use Node.js 24 for the included TypeScript test commands and Python 3.14 for the backend.

```sh
npm --prefix frontend ci
uv --directory backend sync --locked --python 3.14
```

### macOS and Linux (zsh or Bash)

In the backend terminal:

```sh
export LAABH_DATA_MODE=sample LAABH_SEARCH_MODE=local
uv --directory backend run --locked python -m app.build_index
uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a separate frontend terminal:

```sh
export NEXT_TELEMETRY_DISABLED=1 LAABH_BACKEND_URL=http://127.0.0.1:8000
npm --prefix frontend run dev
```

### Windows (PowerShell)

In the backend terminal:

```powershell
$env:LAABH_DATA_MODE = 'sample'
$env:LAABH_SEARCH_MODE = 'local'
uv --directory backend run --locked python -m app.build_index
uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a separate frontend terminal:

```powershell
$env:NEXT_TELEMETRY_DISABLED = '1'
$env:LAABH_BACKEND_URL = 'http://127.0.0.1:8000'
npm --prefix frontend run dev
```

Open [the app](http://127.0.0.1:3000/) using the numeric loopback address. The backend browser origin is fixed to that address and port. [API readiness](http://127.0.0.1:3000/api/health) should show `sample`, `local`, `catalogue_ready: true` and `search_ready: true`. Service `/health` checks report process liveness. To rehearse the production frontend, run `npm --prefix frontend run build` followed by `npm --prefix frontend run start` in the configured frontend terminal. After a fixture change, rebuild the local index and restart the backend.

### Versions observed on macOS arm64

| Layer | Installed versions |
| --- | --- |
| Tools | Node.js 24.22.1, npm 11.19.1, Python 3.14.7, uv 0.13.7 |
| Web | Next.js 16.4.6, React and React DOM 19.3.1, Lucide React 1.84.0 |
| Frontend build | TypeScript 5.9.3, Tailwind CSS and its PostCSS plugin 4.3.5, PostCSS 8.5.34 |
| Backend | FastAPI 0.168.1, Uvicorn 0.58.0, HTTPX 0.29.0, NumPy 2.5.5, Pydantic 2.14.4 |
| Backend checks | pytest 9.2.0, jsonschema 4.26.0 |

The commands were exercised on macOS. Linux and Windows startup are untested in this rehearsal.

## Runtime layout and transfer boundary

```text
fixtures/runtime/
  schemes.json
  eligibility/rules.json
  questions/question-bank.json
  documents/checklists.json
  sources/registry.csv
  sources/evidence.jsonl
  multilingual/retrieval.jsonl
```

Those seven files are the v1 runtime inputs. The adjacent schemas support validation. The README and `utf8.txt` are supporting files. The expected transfer layout is `laabh-data/runtime/` with the same relative inputs. Generated search indexes live under `backend/indexes/` and are keyed by data mode and search mode. Keep them local and rebuild against the validated catalogue.

The runtime adapter assumes UTF-8 input, v1 field shapes, stable unique IDs, resolvable references across the seven files, and paths that resolve inside the chosen runtime tree. Real mode expects release records and rejects fictional `TEST-` IDs. Compatibility with the teammate's actual field values, labels, eligibility expressions and evidence references awaits the folder. See the [v1 data contract](../CONTRACT.md).

## Teammate rehearsal

1. Submit `Mujhe college ki fees bharne mein dikkat ho rahi hai`. The app asks which expenses you mean.
2. Choose the option for both expenses. Use **Edit** beside **Expense type** and switch to tuition only.
3. Choose **Gujarat** on the state question and use **View results** if offered on a follow-up. Open the fictional `TEST-001` tuition card and expand its details and sample evidence.
4. Tick the first mandatory document. The held count should increase by one. The eligibility decision should stay the same.
5. Submit `How do I repair a telescope?` as a fresh search. Expect **No matching schemes**. For a clarification comparison, start the fee query again and type `college fees` as the expense answer. Expect the expense question to stay open and ask for a more specific choice.

## Repeatable checks

Use the backend sample environment above for the backend commands.

```sh
uv --directory backend run --locked python -m app.check_config
uv --directory backend run --locked python -m app.runtime_contract
uv --directory backend run --locked python -m app.build_index
uv --directory backend run --locked pytest -q
uv --directory backend run --locked pytest -q tests/test_search_api.py::test_incomplete_sample_copy_reports_missing_evidence tests/test_search_api.py::test_sample_path_uses_index_and_returned_state
node --test frontend/tests/*.test.ts
npm --prefix frontend run build
```

In PowerShell, use `Get-ChildItem frontend/tests/*.test.ts | ForEach-Object { node --test $_.FullName }` for the frontend test files. The two targeted pytest cases make separate temporary fixture copies, remove evidence from the incomplete copy and follow it with the normal search case. The expected failure names `sources/evidence.jsonl` in the backend log. API readiness is false for both catalogue and search. The indexed search returns `unavailable` with zero results, and the guided metadata and transition routes return HTTP 503.

## Param 2 and remaining work

**Live Param 2: untested.** Configuration flags showed the API key, URL and model settings absent, and the provider factory still gates calls on implementing the confirmed protocol. The official HTTPS endpoint and method, authentication, exact model ID, request and response mapping, role encoding, limits, vector dimensions, rate limits and retry policy remain open. Once the official instructions are available, implement and review the adapter, configure credentials privately on the backend, and rehearse it separately with sample text and a sample-only index using the [provider check instructions](provider-check.md).

Local retrieval uses a small fictional keyword catalogue and deterministic guidance. Results and evidence are for practice. A checklist tick records readiness for that session. Real catalogue compatibility, live provider matching and cross-platform startup remain to be verified. After an authorized transfer, validate the supplied folder, check adapter compatibility, rebuild the correct mode's index, and repeat the smoke tests before using the data.

## Observed results

| Path | Result | Observation |
| --- | --- | --- |
| Frontend production build and tests | Passed | Webpack compilation and TypeScript checks passed. 9 frontend tests passed. |
| Backend suite and v1 validator | Passed | 171 tests passed, and the original fixture tree passed contract validation. |
| Cold local keyword build | Passed | 12 schemes, 85 passages, 285 keyword dimensions. Fingerprint starts with `ef28e7e8c771`. The build used a fresh temporary index. |
| Browser search, edit, evidence and checklist | Passed | The first query asked for expense type with 8 candidates. Both kept 8. Editing to tuition narrowed the count to 5. Gujarat and View results returned `TEST-001`, `TEST-004` and `TEST-009`. The `TEST-001` card showed `TEST-EVID-001` from Sample Circular Sec. 2.1. Checking the sample tuition receipt changed **0 / 1 held** to **1 / 1 held**. |
| Unrelated search and underspecified clarification | Passed | The telescope query returned `no_match` and zero candidates. The typed reply `college fees` kept `expense_type` open with 8 candidates, recorded no answer and asked the user to pick an expense option. |
| Incomplete folder and recovery check | Passed | The copied runtime loaded and indexed before removal. After removal, the index build exited 1, and app startup named the missing file. The paired normal sample test passed after the negative case. All 16 original fixture file hashes matched and `laabh-data/` was absent. |
| Param 2 diagnostic | Failed configuration check | Exit 1 with `missing_configuration`, dimension 0 and zero provider requests. |
| Live Param 2, transferred catalogue, Linux and Windows startup | Untested | Awaiting the approved adapter configuration, an authorized transfer and target OS runs. |

Chrome exercised an isolated production frontend and FastAPI backend on alternate loopback ports. The browser test forwarded the configured local origin on POSTs through the real Next.js proxy so pre-existing services on the default ports could stay running. It used actual fixture responses. The checklist's API-provided guidance text reflects the initial evaluation snapshot and can remain visible after the local held count changes.

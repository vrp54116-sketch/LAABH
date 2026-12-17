# LAABH app handoff

**Frozen on 2026-12-17 in sample mode with local keyword retrieval.** The
app root is the `laabh/` checkout containing this file, `frontend/`,
`backend/` and `fixtures/`. Run the commands below from that root.

## Runtime and folders

| Path | Purpose |
| --- | --- |
| `fixtures/runtime/` | Active fictional catalogue. Runtime contract version 1 uses the bundled JSON Schema Draft 2020-12 schemas. |
| `laabh-data/runtime/` | Expected location after an authorized transfer. The loader requires the same seven relative files. |
| `backend/indexes/` | Generated indexes isolated by data and search mode. |
| `fixtures/evaluation/` | Fictional evaluation queries and labels. Keep transferred evaluation files separately in the ignored root `evaluation/` directory. |
| `backend/.env` | Private server settings. Start from `backend/.env.example` if needed. |

The seven inputs are `schemes.json`, `eligibility/rules.json`,
`questions/question-bank.json`, `documents/checklists.json`,
`sources/registry.csv`, `sources/evidence.jsonl` and
`multilingual/retrieval.jsonl`. Use UTF-8, unique stable IDs and consistent
cross-file references. See [contract v1](CONTRACT.md).

The loader entry point is `app.catalogue.Catalogue.load` in
[repository.py](backend/app/catalogue/repository.py). Runtime path selection
and file parsing live in [adapters.py](backend/app/catalogue/adapters.py).
Modes have isolated roots. Sample mode requires `sample` review status.
Real mode expects `verified` and rejects fixture IDs. The CLI validator
additionally checks the schemas, dates, ordering and references.

## Clean sample launch

Use Node.js 24 for the frontend tests and Python 3.14 with uv for the backend.
Install the locked dependencies first.

```sh
npm --prefix frontend ci
uv --directory backend sync --locked --python 3.14
```

In the backend terminal:

```sh
export LAABH_DATA_MODE=sample LAABH_SEARCH_MODE=local
uv --directory backend run --locked python -m app.runtime_contract
uv --directory backend run --locked python -m app.build_index
uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```sh
export NEXT_TELEMETRY_DISABLED=1 LAABH_BACKEND_URL=http://127.0.0.1:8000
npm --prefix frontend run build
npm --prefix frontend run start
```

| Surface | Address |
| --- | --- |
| UI | [http://127.0.0.1:3000/](http://127.0.0.1:3000/) |
| Same-origin API readiness | [http://127.0.0.1:3000/api/health](http://127.0.0.1:3000/api/health) |
| Backend API and schema | [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| Liveness | [Frontend](http://127.0.0.1:3000/health) and [backend](http://127.0.0.1:8000/health) |

The UI uses `POST /api/search` and `/api/schemes/{id}` routes through
the frontend origin. Readiness should report `sample`, `local`, and
`true` for both catalogue and search. `LAABH_DATA_MODE` selects the
catalogue. `LAABH_SEARCH_MODE` selects the search backend. Process variables
take precedence over `backend/.env`. Restart the backend after changing its
settings. Rebuild the sample index and restart after changing the fixture
catalogue. Set `LAABH_BACKEND_URL` before building the production frontend.

## Freeze results

| Check | Result |
| --- | --- |
| Fresh install and launch | Passed on macOS arm64 with Node 24.22.1 and Python 3.14.7. Installed both locked dependency sets from local caches into an isolated copy, then started both production services. |
| Frontend | Production Webpack build and TypeScript checks passed. `node --test frontend/tests/*.test.ts` passed 9 tests. |
| Backend | `uv --directory backend run --locked pytest -q` equivalent in the fresh venv passed 179 tests, including incomplete catalogue, sample status enforcement, and mocked provider results. |
| Catalogue and index | v1 validation passed. The runtime has 12 fictional scheme records, 13 rules, 7 questions, 15 checklist entries, 12 sources, 13 evidence rows and 24 retrieval rows. The fresh local index has 85 passages and 285 dimensions. |
| Browser | Chrome passed the fee clarification, edit to tuition, Gujarat shortlist, fictional evidence, and receipt check/uncheck. The unrelated query returned no matches. An underspecified typed reply kept the expense question open. Both services ran on alternate loopback ports for the rehearsal, with the allowed origin forwarded on browser POSTs. |
| Fixture isolation | All 12 records loaded with `TEST-` IDs and sample status. The browser returned sample scheme cards and fictional evidence with application links absent. |
| Git file audit | The Git index is empty. Audited all non-ignored files eligible for tracking. Private settings, imported data, generated indexes, and private evaluation files are ignored. The content scan found synthetic test contact values and no real credentials or personal records. Historical machine-specific home paths in status notes were made relative. |
| Live provider | Untested. The diagnostic exited 1 with `missing_configuration`, dimension 0 and zero live requests. Mock tests cover a successful vector and failed calls. |

## Remaining risks

- The transferred data, source facts and label compatibility await the
  authorized folder transfer. Verified-data retrieval and eligibility results
  are unmeasured. [Evaluation draft](EVALUATION.md)
- The fictional income-boundary case still returns manual review where its
  label expects results. The shortlist conservatively flags the sample
  overlap and closed window. Detailed rule evaluation now applies the same
  income bracket as search, with an unresolved result when the bracket
  straddles a rule threshold.
- Live authentication, request and response mapping, provider limits, and
  Param 2 retrieval await the official event API documentation.
  [Provider specification](docs/provider-spec.md)
- Linux and Windows startup and physical mobile-device behavior remain
  unverified. The dependency install used populated caches. The backend
  test client and Node test runner emitted dependency/module warnings while
  their checks passed.

Handoff stops at the sample app. Await later integration instructions.

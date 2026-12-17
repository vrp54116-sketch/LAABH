# LAABH

LAABH is a multilingual, guided search tool for Indian government benefits.
Its interface will help people describe what they need and browse matching
records. Step 01 provides the local application scaffold, two sets of home
and health routes, and synthetic fixtures.

## Role A boundaries

Use the Role A playbook only. The workspace is independent and the teammate
will provide one complete `laabh-data/` folder. Until transfer, develop with
`fixtures/runtime/`. Import the supplied folder only when the user authorizes
the relevant step. Do not create a placeholder data folder, fetch government
records, invent official schemes, or contact the teammate.

The official BharatGen Param 2 Embedding API is the sole permitted AI
integration. Keep its credentials and all API calls on the server. Keep real
environment files private and out of Git. Exclude chatbots, generative
answers, speech recognition, translation models, learned rerankers, and
other AI models. Local keyword search can serve as a development baseline.
Deployment and pushes are outside the current authorization.

## Architecture

| Path | Responsibility |
| --- | --- |
| `frontend/` | Next.js App Router, TypeScript and Tailwind CSS. Owns the guided interface. |
| `backend/app/` | FastAPI routes and the future search and embedding integration. NumPy is installed for search work. |
| `backend/tests/` | Python route tests run by pytest. |
| `fixtures/runtime/` | Synthetic development inputs, currently a UTF-8 text sample. |
| `laabh-data/` | Future team transfer location. Git-ignored. |
| `backend/indexes/` | Reserved local path for future generated indexes. Git-ignored. |
| `STATUS.md` | Step history, check results, blockers and handoff notes. |

Both `/health` routes report process liveness independently. The frontend
and backend run locally on separate loopback ports.

## Local commands

Use Node.js 20.9 or later with npm, and Python 3.14 with uv. Commands below
start from the project root. Run the services in separate terminals.
The frontend scripts use Webpack for the local Tailwind build.

| Task | Command |
| --- | --- |
| Install the locked frontend dependencies | `npm --prefix frontend ci` |
| Install the locked backend dependencies and create `backend/.venv` | `uv --directory backend sync --locked --python 3.14` |
| Start the frontend on port 3000 | `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run dev` |
| Start the backend on port 8000 | `uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000` |
| Build the frontend | `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build` |
| Check frontend types | `NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run typecheck` |
| Test the backend | `uv --directory backend run --locked pytest` |
| Check backend configuration flags | `uv --directory backend run --locked python -m app.check_config` |

### Activating `backend/.venv` and restarting the backend

Run commands from the project root unless noted. Keep `backend/.env` private on the server; restart the backend after editing `backend/.env`.

**macOS (zsh/bash):**

1. Stop any running backend with `Ctrl+C` in its terminal.
2. Activate the virtual environment:
   `source backend/.venv/bin/activate`
3. From `backend/`, verify configuration flags and restart uvicorn:
   `cd backend && python -m app.check_config`
   `uvicorn app.main:app --host 127.0.0.1 --port 8000`
   (Or restart directly from the project root without activating: `uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000`)

**Windows (PowerShell):**

1. Stop any running backend with `Ctrl+C` in its terminal.
2. Activate the virtual environment:
   `.\backend\.venv\Scripts\Activate.ps1`
   (In Command Prompt `cmd.exe`, run `backend\.venv\Scripts\activate.bat` instead.)
3. From `backend\`, verify configuration flags and restart uvicorn:
   `cd backend`
   `python -m app.check_config`
   `uvicorn app.main:app --host 127.0.0.1 --port 8000`
   (Or restart directly from the project root without activating: `uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000`)

The dependency manifests and lockfiles live in `frontend/package.json`,
`frontend/package-lock.json`, `backend/pyproject.toml`, and `backend/uv.lock`.

- Frontend home at [127.0.0.1:3000](http://127.0.0.1:3000/) and [frontend health](http://127.0.0.1:3000/health).
- Backend home at [127.0.0.1:8000](http://127.0.0.1:8000/) and [backend health](http://127.0.0.1:8000/health).

## Four future batch boundaries

The step ranges mark checkpoints. Follow the actual Role A instructions for
each authorized step. Data-dependent work requires the complete transfer.

| Batch | Checkpoint | Boundary |
| --- | --- | --- |
| Steps 02–05 | 05 | Keep pre-transfer development fixture-backed and local. |
| Steps 06–10 | 10 | Use only the supplied folder for any authorized import. Keep data and generated artifacts local and verify with fixtures where the transfer is pending. |
| Steps 11–15 | 15 | Keep search and any authorized BharatGen embedding calls on the backend. Keep the keyword baseline local. |
| Steps 16–20 | 20 | Keep the multilingual experience guided and deterministic outside the permitted embeddings. Verify the authorized flow locally. |

For each new step, read `PROJECT.md` and `STATUS.md` first, implement the
authorized change, run a relevant check, and record actual results, blockers
and next steps in `STATUS.md`. At steps 05, 10, 15 and 20, show a short
checkpoint with tests passed, failures and untested items.

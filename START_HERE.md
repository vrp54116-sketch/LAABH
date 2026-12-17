# START HERE — Running LAABH Locally

This guide gives the fastest, verified commands to launch **LAABH** on your local machine in real-database mode (`LAABH_DATA_MODE=real`, `LAABH_SEARCH_MODE=local`).

## Prerequisites

- **macOS (Apple Silicon / Intel)** or Linux
- **Node.js >= 20.9** (verified with Node `v24.22.1`) and `npm`
- **Python 3.14** and `uv`

## Option 1 — Single Startup Script (Recommended on macOS / Linux)

From the repository root (`/Users/vanshpatel/Desktop/laabh`):

```sh
./start_laabh.sh
```

What `start_laabh.sh` does automatically:
1. Verifies `uv`, `node`, `npm`, and `curl` are installed (and installs locked dependencies if `backend/.venv` or `frontend/node_modules` is missing).
2. Reuses `generated/real-runtime/` (or normalizes read-only `laabh-data/` if needed) and reuses the existing local search index at `backend/indexes/real/local/`.
3. Builds the production frontend if `frontend/.next/BUILD_ID` is absent.
4. Starts the FastAPI backend on `http://127.0.0.1:8000` and the Next.js production server on `http://127.0.0.1:3000`.
5. Waits for `/api/health` on both services, prints the URLs, and shuts down both cleanly on `Ctrl+C`.

## Option 2 — Two-Terminal Manual Launch

### macOS / Linux (`zsh` / `bash`)

**Terminal 1 (Backend):**
```sh
export LAABH_DATA_MODE=real LAABH_SEARCH_MODE=local
uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 (Frontend):**
```sh
export NEXT_TELEMETRY_DISABLED=1 LAABH_BACKEND_URL=http://127.0.0.1:8000
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3000
```

### Windows (PowerShell)

**Terminal 1 (Backend):**
```powershell
$env:LAABH_DATA_MODE = "real"
$env:LAABH_SEARCH_MODE = "local"
uv --directory backend run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 (Frontend):**
```powershell
$env:NEXT_TELEMETRY_DISABLED = "1"
$env:LAABH_BACKEND_URL = "http://127.0.0.1:8000"
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3000
```

## Live URLs

| Surface | URL |
| --- | --- |
| **LAABH Web App** | http://127.0.0.1:3000/ |
| **Same-Origin Health Check** | http://127.0.0.1:3000/api/health |
| **Backend OpenAPI Docs** | http://127.0.0.1:8000/docs |

## Optional: Rebuilding Data & Search Index

Only needed if `laabh-data/` changes:

```sh
uv --directory backend run --locked python -m app.catalogue.real_normalizer
LAABH_DATA_MODE=real LAABH_SEARCH_MODE=local uv --directory backend run --locked python -m app.build_index
```

#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

DATA_MODE="${LAABH_DATA_MODE:-real}"
SEARCH_MODE="${LAABH_SEARCH_MODE:-local}"
BACKEND_HOST="127.0.0.1"
BACKEND_PORT="8000"
FRONTEND_HOST="127.0.0.1"
FRONTEND_PORT="3000"

export LAABH_DATA_MODE="$DATA_MODE"
export LAABH_SEARCH_MODE="$SEARCH_MODE"
export NEXT_TELEMETRY_DISABLED=1
export LAABH_BACKEND_URL="http://${BACKEND_HOST}:${BACKEND_PORT}"

echo "=== LAABH Local Startup (data_mode=${DATA_MODE}, search_mode=${SEARCH_MODE}) ==="

for cmd in uv node npm curl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: required command '$cmd' not found in PATH." >&2
    exit 1
  fi
done

if [ ! -d "backend/.venv" ]; then
  echo "Installing backend dependencies with uv..."
  uv --directory backend sync --locked --python 3.14
fi

if [ ! -d "frontend/node_modules" ]; then
  echo "Installing frontend dependencies with npm ci..."
  npm --prefix frontend ci
fi

if [ "$DATA_MODE" = "real" ] && [ ! -f "laabh-data/runtime/schemes.json" ] && [ ! -f "generated/real-runtime/schemes.json" ]; then
  if [ -d "laabh-data" ]; then
    echo "Normalizing laabh-data/ into generated/real-runtime/..."
    uv --directory backend run --locked python -m app.catalogue.real_normalizer
  else
    echo "Error: laabh-data/ not found for LAABH_DATA_MODE=real." >&2
    exit 1
  fi
fi

INDEX_MANIFEST="backend/indexes/${DATA_MODE}/${SEARCH_MODE}/manifest.json"
if [ ! -f "$INDEX_MANIFEST" ]; then
  echo "Search index missing at ${INDEX_MANIFEST}; building ${SEARCH_MODE} index..."
  uv --directory backend run --locked python -m app.build_index
else
  echo "Reusing existing search index at ${INDEX_MANIFEST}."
fi

if [ ! -f "frontend/.next/BUILD_ID" ]; then
  echo "Building production frontend..."
  npm --prefix frontend run build
fi

if lsof -nP -iTCP:"$BACKEND_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Error: port ${BACKEND_PORT} is already in use. Stop the existing backend process first." >&2
  exit 1
fi
if lsof -nP -iTCP:"$FRONTEND_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Error: port ${FRONTEND_PORT} is already in use. Stop the existing frontend process first." >&2
  exit 1
fi

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  local code=$?
  echo ""
  echo "Shutting down LAABH services..."
  [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null || true
  [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null || true
  wait "$FRONTEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" 2>/dev/null || true
  exit "$code"
}
trap cleanup INT TERM EXIT

echo "Starting backend on http://${BACKEND_HOST}:${BACKEND_PORT}..."
uv --directory backend run --locked uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT" &
BACKEND_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://${BACKEND_HOST}:${BACKEND_PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

if ! curl -fsS "http://${BACKEND_HOST}:${BACKEND_PORT}/api/health" >/dev/null 2>&1; then
  echo "Error: backend failed to start on http://${BACKEND_HOST}:${BACKEND_PORT}" >&2
  exit 1
fi

echo "Starting frontend on http://${FRONTEND_HOST}:${FRONTEND_PORT}..."
npm --prefix frontend run start -- --hostname "$FRONTEND_HOST" --port "$FRONTEND_PORT" &
FRONTEND_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://${FRONTEND_HOST}:${FRONTEND_PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

if ! curl -fsS "http://${FRONTEND_HOST}:${FRONTEND_PORT}/api/health" >/dev/null 2>&1; then
  echo "Error: frontend failed to start on http://${FRONTEND_HOST}:${FRONTEND_PORT}" >&2
  exit 1
fi

echo ""
echo "LAABH is running:"
echo "  App UI:          http://${FRONTEND_HOST}:${FRONTEND_PORT}/"
echo "  API Health:      http://${FRONTEND_HOST}:${FRONTEND_PORT}/api/health"
echo "  Backend Docs:    http://${BACKEND_HOST}:${BACKEND_PORT}/docs"
echo "Press Ctrl+C to stop both services."
echo ""

wait "$BACKEND_PID" "$FRONTEND_PID"

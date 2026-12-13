#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ -d .venv ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

export PYTHONPATH="$ROOT_DIR/backend"
echo "[NEXUS] Starting FastAPI backend on http://127.0.0.1:8000"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload &
BACK_PID=$!

cleanup() {
  kill "$BACK_PID" 2>/dev/null || true
}
trap cleanup EXIT

if [ -d "$ROOT_DIR/frontend/node_modules" ]; then
  echo "[NEXUS] Starting Vite frontend on http://localhost:5173"
  cd "$ROOT_DIR/frontend"
  npm run dev
else
  wait "$BACK_PID"
fi

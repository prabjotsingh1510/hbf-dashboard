#!/usr/bin/env bash
# run.sh - start the FastAPI dev server (run from backend/). Port: $1 or APP_PORT or 8000.
set -euo pipefail
PYTHON="python"; [ -x .venv/bin/python ] && PYTHON=.venv/bin/python
PORT="${1:-${APP_PORT:-8000}}"
exec "$PYTHON" -m uvicorn app.main:app --reload --port "$PORT"

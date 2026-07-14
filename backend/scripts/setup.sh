#!/usr/bin/env bash
# setup.sh - create the virtual environment and install dependencies (run from backend/).
set -euo pipefail
if [ ! -d .venv ]; then
  echo "Creating virtual environment (.venv)..."
  (python3.12 -m venv .venv) 2>/dev/null || python3 -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e ".[dev]"
[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example - set DATABASE_URL."; }
echo "Setup complete."

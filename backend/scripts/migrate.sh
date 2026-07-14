#!/usr/bin/env bash
# migrate.sh - apply database migrations (alembic upgrade). Target: $1 or head.
set -euo pipefail
PYTHON="python"; [ -x .venv/bin/python ] && PYTHON=.venv/bin/python
exec "$PYTHON" -m alembic upgrade "${1:-head}"

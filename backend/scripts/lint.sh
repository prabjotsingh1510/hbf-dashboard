#!/usr/bin/env bash
# lint.sh - lint with ruff. Pass --fix to auto-fix.
set -euo pipefail
PYTHON="python"; [ -x .venv/bin/python ] && PYTHON=.venv/bin/python
exec "$PYTHON" -m ruff check app tests "$@"

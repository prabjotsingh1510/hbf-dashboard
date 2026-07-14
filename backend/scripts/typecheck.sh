#!/usr/bin/env bash
# typecheck.sh - static type-check with mypy (strict).
set -euo pipefail
PYTHON="python"; [ -x .venv/bin/python ] && PYTHON=.venv/bin/python
exec "$PYTHON" -m mypy app

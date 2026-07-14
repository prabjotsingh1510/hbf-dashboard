#!/usr/bin/env bash
# test.sh - run the test suite (pytest). Extra args pass through.
set -euo pipefail
PYTHON="python"; [ -x .venv/bin/python ] && PYTHON=.venv/bin/python
exec "$PYTHON" -m pytest "$@"

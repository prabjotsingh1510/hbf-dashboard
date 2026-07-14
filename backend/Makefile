# Makefile for the Dabble Analytics backend (Unix/macOS/Git-Bash).
# On native Windows use the PowerShell scripts in scripts/ instead.
# Override the interpreter with:  make install PYTHON=python3.12
PYTHON ?= python
VENV_PY := .venv/bin/python

.PHONY: install run test lint typecheck migrate rollback clean help

help:
	@echo "Targets: install run test lint typecheck migrate rollback clean"

install:      ## create venv and install the project with dev extras
	$(PYTHON) -m venv .venv
	$(VENV_PY) -m pip install --upgrade pip
	$(VENV_PY) -m pip install -e ".[dev]"

run:          ## start the dev server (uvicorn, reload)
	$(VENV_PY) -m uvicorn app.main:app --reload

test:         ## run the test suite
	$(VENV_PY) -m pytest

lint:         ## lint with ruff
	$(VENV_PY) -m ruff check app tests

typecheck:    ## static type-check with mypy
	$(VENV_PY) -m mypy app

migrate:      ## apply migrations to head
	$(VENV_PY) -m alembic upgrade head

rollback:     ## roll back one migration
	$(VENV_PY) -m alembic downgrade -1

clean:        ## remove caches and build artifacts
	find . -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
	rm -rf .pytest_cache .mypy_cache .ruff_cache build *.egg-info

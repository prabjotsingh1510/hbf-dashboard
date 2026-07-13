"""Scheduler seam (reserved).

ARCHITECTURE.md places cron/job registration (ingestion syncs + the weekly report run) in this
module. The backend-foundation milestone deliberately implements no jobs and pulls in no
scheduling dependency — the tech stack for this milestone does not include a scheduler library.

This module exists only to reserve the architectural seam. :func:`register_jobs` is a typed no-op
today; a later milestone will register concrete jobs here (and add the corresponding dependency)
without changing the call site in ``app/main.py``.
"""

from __future__ import annotations

from fastapi import FastAPI
from loguru import logger


def register_jobs(app: FastAPI) -> None:
    """Register scheduled jobs against the application (no-op in this milestone).

    Kept intentionally empty so the startup wiring can call it unconditionally. When ingestion and
    reporting land, this is where their schedules are registered.
    """
    logger.debug("Scheduler seam initialised; no jobs registered in the backend-foundation milestone.")

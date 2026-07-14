"""Startup (runtime) validation.

Most configuration is validated when :class:`~app.core.config.Settings` is constructed (missing or
malformed variables raise immediately). This module adds the runtime checks Pydantic can't express —
Python version and a writable log directory — and fails fast with a single, actionable message so a
misconfigured deployment never limps along half-broken.
"""

from __future__ import annotations

import sys
from pathlib import Path

from app.core.config import Settings

#: Minimum supported Python version.
MINIMUM_PYTHON: tuple[int, int] = (3, 12)


class StartupValidationError(RuntimeError):
    """Raised when the runtime environment is not fit to start the application."""


def validate_runtime(settings: Settings) -> None:
    """Validate the runtime environment, raising :class:`StartupValidationError` on any problem."""
    errors: list[str] = []

    if sys.version_info < MINIMUM_PYTHON:
        running = ".".join(str(part) for part in sys.version_info[:3])
        required = ".".join(str(part) for part in MINIMUM_PYTHON)
        errors.append(f"Python {required}+ is required, but {running} is running.")

    if not settings.database_url:
        errors.append("DATABASE_URL is not set.")

    log_dir = Path(settings.log_dir)
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        errors.append(f"Log directory {str(log_dir)!r} is not writable: {exc}.")

    if errors:
        raise StartupValidationError(
            "Startup validation failed:\n  - " + "\n  - ".join(errors)
        )

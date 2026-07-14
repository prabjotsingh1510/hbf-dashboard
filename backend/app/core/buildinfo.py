"""Build/version information surfaced by the ``/version`` endpoint.

Values are best-effort and read at most once: the git sha comes from an environment variable (set by
CI) or, failing that, a short ``git`` call; the build timestamp is a CI-provided placeholder.
"""

from __future__ import annotations

import os
import platform
import subprocess
from functools import lru_cache

from app import __version__


def get_application_version() -> str:
    """The application version."""
    return __version__


def get_python_version() -> str:
    """The running Python version, e.g. ``3.12.6``."""
    return platform.python_version()


@lru_cache
def get_git_sha() -> str | None:
    """Return the short git sha from ``GIT_SHA``/``BUILD_SHA`` env, or a ``git`` call, or ``None``."""
    env_sha = os.getenv("GIT_SHA") or os.getenv("BUILD_SHA")
    if env_sha:
        return env_sha
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    sha = result.stdout.strip()
    return sha or None


def get_build_timestamp() -> str | None:
    """Return the build timestamp from ``BUILD_TIMESTAMP`` (set by CI), or ``None`` (placeholder)."""
    return os.getenv("BUILD_TIMESTAMP")

"""Request and correlation id generation.

A **request id** is unique per HTTP attempt; a **correlation id** ties together all requests made
within one logical operation (e.g. a whole connector run), so logs and sync history can be joined.
"""

from __future__ import annotations

import uuid

REQUEST_ID_HEADER = "X-Request-ID"
CORRELATION_ID_HEADER = "X-Correlation-ID"


def new_request_id() -> str:
    """Return a fresh, unique request id."""
    return uuid.uuid4().hex


def new_correlation_id() -> str:
    """Return a fresh correlation id for a logical operation."""
    return uuid.uuid4().hex

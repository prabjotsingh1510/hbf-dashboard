"""Standard error response models.

Every handled error is serialized through :class:`ErrorResponse` so API consumers always receive
the same envelope shape regardless of which handler produced it.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """The body of a standard error envelope."""

    type: str = Field(description="Machine-readable error category, e.g. 'validation_error'.")
    message: str = Field(description="Human-readable description of what went wrong.")
    detail: Any | None = Field(
        default=None,
        description="Optional structured context (e.g. field-level validation errors).",
    )


class ErrorResponse(BaseModel):
    """Consistent top-level error envelope: ``{\"error\": {...}}``."""

    error: ErrorDetail

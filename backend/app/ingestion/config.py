"""Connector configuration base.

``ConnectorConfig`` holds the settings every connector needs; platform connectors subclass it to add
their own options in later milestones. Secrets are NOT stored here — credentials come from
environment-backed settings, and this object only carries operational parameters.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.repositories import DEFAULT_BATCH_SIZE


class ConnectorConfig(BaseModel):
    """Operational configuration shared by all connectors."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(description="Stable connector identity, written to system.etl_runs.source.")
    batch_size: int = Field(default=DEFAULT_BATCH_SIZE, ge=1, description="Rows per bulk statement.")
    max_retries: int = Field(default=0, ge=0, description="Additional attempts on transient errors.")
    request_timeout_seconds: float = Field(
        default=30.0, gt=0, description="Per-request timeout for the (future) API client."
    )
    enabled: bool = Field(default=True, description="Allows disabling a connector without code changes.")

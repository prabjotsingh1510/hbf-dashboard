"""Connector health for Meta Ads.

Reports a rolled-up status (healthy / degraded / unhealthy) plus the underlying signals:
configuration validity, whether authentication is configured, and whether dry-run is enabled. A pure
inspection of the config — it makes no requests. Mirrors ``shopify/health.py`` so an operator sees the
same shape for every connector.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.integrations.meta.config import MetaConfig


class HealthStatus(enum.Enum):
    """Rolled-up connector health."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass
class ConnectorHealth:
    """A connector health report."""

    status: HealthStatus
    configuration_valid: bool
    authentication_configured: bool
    dry_run_enabled: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    last_validation: datetime | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "configuration_valid": self.configuration_valid,
            "authentication_configured": self.authentication_configured,
            "dry_run_enabled": self.dry_run_enabled,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "last_validation": self.last_validation.isoformat() if self.last_validation else None,
        }


def check_health(config: MetaConfig) -> ConnectorHealth:
    """Inspect the Meta config and return a :class:`ConnectorHealth` report."""
    warnings: list[str] = []
    errors: list[str] = []

    # account_id defaults to "0" (unset); a real account is required for any edge to resolve.
    configuration_valid = bool(config.account_id) and config.account_id != "0"
    if not configuration_valid:
        errors.append("Meta ad-account id is not configured (META_ACCOUNT_ID).")

    authentication_configured = config.has_token
    if not authentication_configured:
        warnings.append(
            "Meta access token is not configured (expected during the infrastructure milestone)."
        )

    if not config.dry_run:
        warnings.append("Dry-run is disabled; live requests would be made.")

    if errors:
        status = HealthStatus.UNHEALTHY
    elif warnings:
        status = HealthStatus.DEGRADED
    else:
        status = HealthStatus.HEALTHY

    return ConnectorHealth(
        status=status,
        configuration_valid=configuration_valid,
        authentication_configured=authentication_configured,
        dry_run_enabled=config.dry_run,
        warnings=warnings,
        errors=errors,
        last_validation=datetime.now(UTC),
    )

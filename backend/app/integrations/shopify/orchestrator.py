"""Shopify sync orchestrator.

Coordinates configuration/authentication/endpoint validation and the dry run. The real sync methods
(``run_full`` / ``run_incremental`` / ``resume``) are reserved for a future milestone and raise
``NotImplementedError`` — they are intentionally not implemented here.
"""

from __future__ import annotations

from typing import NoReturn

from loguru import logger

from app.integrations.shopify.auth import validate_token
from app.integrations.shopify.config import ShopifyConfig
from app.integrations.shopify.dry_run import DryRunner, DryRunResult
from app.integrations.shopify.endpoints import ShopifyEndpoints
from app.integrations.shopify.exceptions import ConfigurationError
from app.integrations.shopify.health import check_health


class ShopifyOrchestrator:
    """Validates the connector and runs the dry run. No real sync in this milestone."""

    def __init__(self, config: ShopifyConfig, *, dry_runner: DryRunner | None = None) -> None:
        self._config = config
        self._endpoints = ShopifyEndpoints(config.api_version)
        self._dry_runner = dry_runner or DryRunner(config)

    # ------------------------------------------------------------------ validation
    def validate_configuration(self) -> None:
        """Validate the configuration, raising :class:`ConfigurationError` on any problem."""
        if not self._config.store:
            raise ConfigurationError("Shopify store is not configured.")
        if not self._config.base_url.startswith("https://"):
            raise ConfigurationError(f"Unexpected base URL: {self._config.base_url!r}.")

    def validate_authentication(self) -> bool:
        """Report whether authentication is configured (no live request).

        Returns ``True`` when a token is set (and passes basic validation); ``False`` when absent —
        which is allowed in this milestone.
        """
        if self._config.has_token:
            validate_token(self._config.access_token)
            return True
        return False

    def validate_endpoints(self) -> dict[str, str]:
        """Return the resolved top-level endpoint paths, verifying the API version is applied."""
        paths = self._endpoints.top_level_paths()
        for name, path in paths.items():
            if self._config.api_version not in path:
                raise ConfigurationError(f"Endpoint {name!r} did not include the API version.")
        return paths

    # ------------------------------------------------------------------ dry run
    def run_dry(self) -> DryRunResult:
        """Validate configuration, run the dry run, and attach a health report."""
        self.validate_configuration()
        result = self._dry_runner.run()
        result.health = check_health(self._config)
        logger.info(
            "Shopify dry-run complete: {} records across {} resources (status={}).",
            result.total_records(),
            len(result.records_by_resource),
            result.health.status.value,
        )
        return result

    # ------------------------------------------------------------------ future (reserved)
    def run_full(self) -> NoReturn:
        raise NotImplementedError("run_full is a future milestone (the first real sync).")

    def run_incremental(self) -> NoReturn:
        raise NotImplementedError("run_incremental is a future milestone.")

    def resume(self) -> NoReturn:
        raise NotImplementedError("resume is a future milestone.")

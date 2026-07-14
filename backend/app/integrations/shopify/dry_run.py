"""Dry-run mode: read mock JSON, validate, collect metrics, and STOP.

The dry run proves the whole read path (config → endpoints → validation → pagination shape → metrics)
without any network, credentials, or persistence. It **never** maps DTOs, calls repositories, or writes
to the database — it loads the bundled ``mock/*.json`` fixtures, validates their envelopes, counts
records, and reports metrics.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.integrations.shopify.config import ShopifyConfig
from app.integrations.shopify.exceptions import ConfigurationError, InvalidResponseError
from app.integrations.shopify.health import ConnectorHealth
from app.integrations.shopify.metrics import ShopifyMetrics
from app.integrations.shopify.validator import ShopifyResponseValidator

#: Directory holding the bundled sample payloads.
MOCK_DIR: Path = Path(__file__).resolve().parent / "mock"

#: Resource (root key) -> mock file name.
MOCK_FILES: dict[str, str] = {
    "orders": "sample_orders.json",
    "products": "sample_products.json",
    "customers": "sample_customers.json",
    "refunds": "sample_refunds.json",
    "transactions": "sample_transactions.json",
}


@dataclass
class DryRunResult:
    """The outcome of a dry run: per-resource record counts, metrics, and (optional) health."""

    records_by_resource: dict[str, int] = field(default_factory=dict)
    metrics: ShopifyMetrics = field(default_factory=ShopifyMetrics)
    health: ConnectorHealth | None = None

    def total_records(self) -> int:
        return sum(self.records_by_resource.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "records_by_resource": dict(self.records_by_resource),
            "total_records": self.total_records(),
            "metrics": self.metrics.to_dict(),
            "health": self.health.to_dict() if self.health is not None else None,
        }


class DryRunner:
    """Loads and validates the mock payloads, collecting metrics — no HTTP, no DB, no DTOs."""

    def __init__(
        self,
        config: ShopifyConfig,
        *,
        mock_dir: Path = MOCK_DIR,
        validator: ShopifyResponseValidator | None = None,
    ) -> None:
        self._config = config
        self._mock_dir = Path(mock_dir)
        self._validator = validator or ShopifyResponseValidator()

    def run(self) -> DryRunResult:
        """Read each mock file, validate it, count records, and collect metrics."""
        metrics = ShopifyMetrics()
        metrics.start()
        records_by_resource: dict[str, int] = {}

        for root_key, filename in MOCK_FILES.items():
            payload, num_bytes = self._load(filename)
            records = self._validator.validate_payload(payload, root_key=root_key)
            metrics.record_call(num_bytes=num_bytes)  # a simulated call per resource
            metrics.record_page()
            metrics.record_records(len(records))
            records_by_resource[root_key] = len(records)

        metrics.finish()
        # STOP here: no DTO mapping, no repositories, no persistence.
        return DryRunResult(records_by_resource=records_by_resource, metrics=metrics)

    def _load(self, filename: str) -> tuple[Any, int]:
        path = self._mock_dir / filename
        if not path.exists():
            raise ConfigurationError(f"Mock payload not found: {path}")
        raw = path.read_bytes()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise InvalidResponseError(f"Invalid mock JSON in {filename}: {exc}") from exc
        return data, len(raw)

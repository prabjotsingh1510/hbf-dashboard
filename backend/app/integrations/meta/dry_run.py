"""Dry-run mode: read mock JSON, validate, collect metrics, and STOP.

The dry run proves the whole read path (config -> endpoints -> validation -> pagination shape ->
metrics) without any network, credentials, or persistence. It **never** maps DTOs, calls repositories,
or writes to the database — it loads the bundled ``mock/*.json`` fixtures, validates their ``data``
envelopes, counts records, and reports metrics. Mirrors ``shopify/dry_run.py``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.integrations.meta.config import MetaConfig
from app.integrations.meta.endpoints import MetaResource
from app.integrations.meta.exceptions import ConfigurationError, InvalidResponseError
from app.integrations.meta.health import ConnectorHealth
from app.integrations.meta.metrics import MetaMetrics
from app.integrations.meta.validator import MetaResponseValidator

#: Directory holding the bundled sample payloads.
MOCK_DIR: Path = Path(__file__).resolve().parent / "mock"

#: Resource -> mock file name. Keyed by the resource (Meta's envelope key is always ``data``).
MOCK_FILES: dict[str, str] = {
    MetaResource.CAMPAIGNS.value: "sample_campaigns.json",
    MetaResource.ADSETS.value: "sample_adsets.json",
    MetaResource.ADS.value: "sample_ads.json",
    MetaResource.INSIGHTS.value: "sample_insights.json",
}


@dataclass
class DryRunResult:
    """The outcome of a dry run: per-resource record counts, metrics, and (optional) health."""

    records_by_resource: dict[str, int] = field(default_factory=dict)
    metrics: MetaMetrics = field(default_factory=MetaMetrics)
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
        config: MetaConfig,
        *,
        mock_dir: Path = MOCK_DIR,
        validator: MetaResponseValidator | None = None,
    ) -> None:
        self._config = config
        self._mock_dir = Path(mock_dir)
        self._validator = validator or MetaResponseValidator()

    def run(self) -> DryRunResult:
        """Read each mock file, validate its ``data`` envelope, count records, collect metrics."""
        metrics = MetaMetrics()
        metrics.start()
        records_by_resource: dict[str, int] = {}

        for resource, filename in MOCK_FILES.items():
            payload, num_bytes = self._load(filename)
            records = self._validator.validate_payload(payload)
            # Prove the paging envelope parses too, without following it (no HTTP).
            self._validator.next_cursor(payload)
            metrics.record_call(num_bytes=num_bytes)
            metrics.record_page()
            metrics.record_records(len(records))
            records_by_resource[resource] = len(records)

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

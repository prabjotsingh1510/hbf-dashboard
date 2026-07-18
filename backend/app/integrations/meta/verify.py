"""Meta Ads verification / dry-run CLI.

    python -m app.integrations.meta.verify              # verification pass
    python -m app.integrations.meta.verify --dry-run    # dry-run report

Both are read-only against bundled mock payloads: no live Graph call, no database writes. Exit code
is 0 only when connector health is ``healthy`` — before an account id and token are configured it
reports the "not ready yet" state and exits 1, which is expected. Mirrors ``shopify/verify.py``.
"""

from __future__ import annotations

import argparse
import sys

from app.integrations.meta.config import MetaConfig
from app.integrations.meta.dry_run import DryRunner
from app.integrations.meta.endpoints import MetaEndpoints, MetaResource
from app.integrations.meta.health import check_health
from app.integrations.meta.orchestrator import MetaOrchestrator

RULE = "===================================="


def _dry_run(config: MetaConfig) -> int:
    runner = DryRunner(config)
    result = runner.run()
    health = check_health(config)
    result.health = health

    print(RULE)
    print("META ADS DRY RUN")
    print(RULE)
    print("Configuration")
    print(f"Dry Run Enabled      {'Yes' if config.dry_run else 'No'}")
    print(f"Authentication       {'Configured' if health.authentication_configured else 'Not configured'}")
    print(f"Account              {config.account_edge}")
    print(f"API Version          {config.api_version}")
    print("------------------------------------")
    for resource in ("campaigns", "adsets", "ads", "insights"):
        print(f"{resource.capitalize():<20} {result.records_by_resource.get(resource, 0)}")
    print("------------------------------------")
    metrics = result.metrics
    print("Metrics")
    print(f"Records              {result.total_records()}")
    print(f"Pages                {metrics.pages}")
    duration = metrics.duration_seconds if metrics.duration_seconds is not None else 0.0
    print(f"Duration             {duration:.3f}s")
    print(f"Bytes                {metrics.bytes_downloaded}")
    print("------------------------------------")
    print("Connector Health")
    print(f"Warnings             {len(health.warnings)}")
    print(f"Status               {health.status.value}")
    print(RULE)
    return 0 if health.status.value == "healthy" else 1


def _verify(config: MetaConfig) -> int:
    print(RULE)
    print("META ADS VERIFICATION PASS")
    print(RULE)
    orchestrator = MetaOrchestrator(config)
    endpoints = MetaEndpoints(config.api_version, config.account_edge)

    try:
        print("Checking Configuration... ", end="")
        orchestrator.validate_configuration()
        print("OK")

        print("Checking Endpoints...     ", end="")
        paths = orchestrator.validate_endpoints()
        assert set(paths) == {"campaigns", "adsets", "ads", "insights"}
        assert endpoints.default_fields(MetaResource.CAMPAIGNS)  # field selections resolve
        print("OK")

        print("Executing Dry Run...      ", end="")
        result = orchestrator.run_dry()
        print(f"OK (validated {result.total_records()} mock records)")

        print("Checking Connector Health...", end=" ")
        health = check_health(config)
        print(f"OK (status: {health.status.value})")

        print(RULE)
        if health.status.value == "healthy":
            print("VERIFICATION SUCCESS")
            print(RULE)
            return 0
        print(f"VERIFICATION INCOMPLETE (health: {health.status.value})")
        for warning in health.warnings:
            print(f"  - {warning}")
        for error in health.errors:
            print(f"  ! {error}")
        print("See docs/META_INFRASTRUCTURE.md before the first live sync.")
        print(RULE)
        return 1
    except Exception as exc:  # noqa: BLE001 - a CLI reports failures, it does not traceback at the user
        print("FAILED")
        print(f"Error: {exc}")
        print(RULE)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="meta.verify", description="Verify the Meta connector (no writes)."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the dry-run report instead of the verification pass."
    )
    args = parser.parse_args(argv)

    config = MetaConfig()
    return _dry_run(config) if args.dry_run else _verify(config)


if __name__ == "__main__":
    sys.exit(main())

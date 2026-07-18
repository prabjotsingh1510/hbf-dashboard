#!/usr/bin/env python3
"""Shopify synchronisation CLI — the operational entry point for the connector.

Credentials are read from ``backend/.env`` via ``ShopifyConfig`` (``SHOPIFY_STORE`` /
``SHOPIFY_ACCESS_TOKEN`` / ``SHOPIFY_API_VERSION``). Nothing is ever hardcoded, no token is printed,
and no value is prompted for.

    python scripts/shopify_sync.py --health                     # config + connectivity, no writes
    python scripts/shopify_sync.py --dry-run                    # read-only probe, no writes
    python scripts/shopify_sync.py --last-days 30               # limited sync
    python scripts/shopify_sync.py --since 2024-01-01           # limited sync from a date
    python scripts/shopify_sync.py --full                       # historical backfill
    python scripts/shopify_sync.py --resume                     # continue interrupted work

Safety: a **write** requires an explicit window (``--last-days`` / ``--since`` / ``--full`` /
``--resume``). Running it bare prints help and exits non-zero rather than defaulting to a full
backfill of someone's store.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.core.config import get_settings  # noqa: E402 - must follow the sys.path bootstrap
from app.core.logging import configure_logging  # noqa: E402
from app.db.database import Database  # noqa: E402
from app.ingestion.results import SyncSummary  # noqa: E402
from app.ingestion.shopify import ENTITIES, ShopifyConnector, ShopifyConnectorConfig  # noqa: E402
from app.integrations.shopify.client import ShopifyClient  # noqa: E402
from app.integrations.shopify.config import ShopifyConfig  # noqa: E402
from app.integrations.shopify.endpoints import ShopifyEndpoints  # noqa: E402
from app.integrations.shopify.health import check_health  # noqa: E402

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_MISUSE = 2

RULE = "=" * 68


def _print_header(title: str, config: ShopifyConfig) -> None:
    print(RULE)
    print(f"SHOPIFY SYNC — {title}")
    print(RULE)
    print(f"Store            {config.store}")
    print(f"API version      {config.api_version}")
    # Presence only; the value is never printed.
    print(f"Token            {'configured' if config.access_token else 'NOT configured'}")
    print(RULE)


def _print_summary(summary: SyncSummary) -> None:
    print(RULE)
    print(f"{'ENTITY':<18} {'STATUS':<9} {'READ':>8} {'WRITTEN':>8}  ERROR")
    for result in summary.results:
        stats = result.statistics
        error = (result.error_message or "")[:38]
        print(
            f"{result.entity:<18} {result.status.value:<9} "
            f"{stats.records_processed:>8} {stats.inserted + stats.updated:>8}  {error}"
        )
    totals = summary.totals
    print(RULE)
    print(
        f"{'TOTAL':<18} {summary.status.value:<9} "
        f"{totals.records_processed:>8} {totals.inserted + totals.updated:>8}"
    )
    if totals.skipped:
        print(f"skipped: {totals.skipped} (children whose order was not in the raw layer)")
    print(RULE)


def _resolve_window(args: argparse.Namespace) -> datetime | None:
    """Turn --last-days/--since into an `updated_at_min`; None means 'everything'."""
    if args.last_days is not None:
        return datetime.now(UTC) - timedelta(days=args.last_days)
    if args.since is not None:
        return datetime.fromisoformat(args.since).replace(tzinfo=UTC)
    return None


def _health(config: ShopifyConfig) -> int:
    """Report configuration + connector health. Never writes; never calls Shopify."""
    _print_header("HEALTH", config)
    health = check_health(config)
    print(f"Status                 {health.status.value}")
    print(f"Configuration valid    {health.configuration_valid}")
    print(f"Authentication ready   {health.authentication_configured}")
    print(f"Dry-run enabled        {health.dry_run_enabled}")
    for warning in health.warnings:
        print(f"  warning: {warning}")
    for error in health.errors:
        print(f"  error  : {error}")

    settings = get_settings()
    database = Database(settings)
    try:
        reachable = database.ping()
        print(f"Database               {'connected' if reachable else 'unreachable'}")
        if reachable:
            print(f"Migration revision     {database.current_revision() or 'none'}")
    finally:
        database.dispose()

    print(RULE)
    return EXIT_OK if health.status.value == "healthy" else EXIT_FAILED


def _dry_run(config: ShopifyConfig, args: argparse.Namespace) -> int:
    """Authenticate, verify each endpoint, read ONE page, validate it. Writes nothing.

    This is the pre-flight for a real sync: it proves the token, scopes, endpoint paths, and payload
    shapes against the live API without opening a database session at all.
    """
    _print_header("DRY RUN (read-only — no database writes)", config)
    if not config.access_token:
        print("No SHOPIFY_ACCESS_TOKEN configured — cannot probe the API.")
        print("See docs/SHOPIFY_LIVE_SETUP.md, then re-run.")
        print(RULE)
        return EXIT_FAILED

    endpoints = ShopifyEndpoints(config.api_version)
    window = _resolve_window(args)
    params: dict[str, object] = {"limit": 1}
    if window is not None:
        params["updated_at_min"] = window.isoformat()

    probes: list[tuple[str, str, dict[str, object]]] = [
        ("orders", endpoints.orders, {**params, "status": "any"}),
        ("products", endpoints.products, dict(params)),
        ("collections", endpoints.collections, dict(params)),
        ("customers", endpoints.customers, dict(params)),
        ("locations", endpoints.locations, {}),
    ]
    root_keys = {
        "orders": "orders",
        "products": "products",
        "collections": "custom_collections",
        "customers": "customers",
        "locations": "locations",
    }

    failures = 0
    location_ids: list[int] = []
    with ShopifyClient(config) as client:
        for label, path, probe_params in probes:
            try:
                records = client.get_records(path, root_key=root_keys[label], params=probe_params)
                if label == "locations":
                    location_ids = [int(r["id"]) for r in records if isinstance(r, dict)]
                print(f"  {label:<12} OK   ({len(records)} record(s) validated)")
            except Exception as exc:  # noqa: BLE001 - a probe reports, it does not crash the CLI
                failures += 1
                print(f"  {label:<12} FAIL {type(exc).__name__}: {exc}")

        # Inventory is only queryable once a location is known.
        try:
            if location_ids:
                records = client.get_records(
                    endpoints.inventory_levels,
                    root_key="inventory_levels",
                    params={"limit": 1, "location_ids": ",".join(map(str, location_ids[:50]))},
                )
                print(f"  {'inventory':<12} OK   ({len(records)} record(s) validated)")
            else:
                print(f"  {'inventory':<12} SKIP (no locations resolved)")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"  {'inventory':<12} FAIL {type(exc).__name__}: {exc}")

        metrics = client.metrics
        print(RULE)
        print(f"API calls {metrics.requests} · retries {metrics.retries} · bytes {metrics.bytes_downloaded}")

    print("No database writes were performed." if not failures else f"{failures} probe(s) failed.")
    print(RULE)
    return EXIT_OK if failures == 0 else EXIT_FAILED


def _sync(config: ShopifyConfig, args: argparse.Namespace) -> int:
    """Run the connector. This WRITES to the raw layer."""
    window = _resolve_window(args)
    title = "RESUME" if args.resume else ("HISTORICAL BACKFILL" if args.full else "LIMITED SYNC")
    _print_header(title, config)
    if not config.access_token:
        print("No SHOPIFY_ACCESS_TOKEN configured — refusing to sync.")
        print(RULE)
        return EXIT_FAILED
    print(f"Window           {'from ' + window.isoformat() if window else 'all history'}")
    print(f"Entities         {', '.join(args.entities or ENTITIES)}")
    print(f"Resume           {args.resume}")
    print(RULE)

    connector_config = ShopifyConnectorConfig(source="shopify", updated_at_min=window)
    settings = get_settings()
    database = Database(settings)
    try:
        with ShopifyClient(config) as client, database.session_factory() as session:
            connector = ShopifyConnector(
                session,
                connector_config,
                client,
                ShopifyEndpoints(config.api_version),
                entities=args.entities,
                resume=args.resume,
                max_pages=args.max_pages,
            )
            summary = connector.run()
        _print_summary(summary)
        print(connector.metrics.to_dict())
    finally:
        database.dispose()

    return EXIT_OK if summary.status.value in {"success", "partial"} else EXIT_FAILED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shopify_sync.py",
        description="Synchronise Shopify into the raw layer. Credentials come from backend/.env.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--health", action="store_true", help="Report config/DB health; no API calls, no writes.")
    mode.add_argument("--dry-run", action="store_true", help="Probe the API read-only; no writes.")
    mode.add_argument("--full", action="store_true", help="Historical backfill (all history).")
    mode.add_argument("--resume", action="store_true", help="Continue from stored checkpoints.")

    window = parser.add_mutually_exclusive_group()
    window.add_argument("--last-days", type=int, metavar="N", help="Only records updated in the last N days.")
    window.add_argument("--since", metavar="YYYY-MM-DD", help="Only records updated on/after this date.")

    parser.add_argument(
        "--entities", nargs="+", choices=ENTITIES, metavar="ENTITY",
        help=f"Limit to specific entities. Choices: {', '.join(ENTITIES)}",
    )
    parser.add_argument("--max-pages", type=int, metavar="N", help="Stop each job after N pages (smoke tests).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(get_settings())
    config = ShopifyConfig()

    if args.since is not None:
        try:
            datetime.fromisoformat(args.since)
        except ValueError:
            print(f"--since must be YYYY-MM-DD, got: {args.since}")
            return EXIT_MISUSE

    if args.health:
        return _health(config)
    if args.dry_run:
        return _dry_run(config, args)
    if args.full or args.resume or args.last_days is not None or args.since is not None:
        return _sync(config, args)

    # No mode chosen: never silently backfill a live store.
    build_parser().print_help()
    print("\nRefusing to run: choose --health, --dry-run, --last-days N, --since DATE, --full or --resume.")
    return EXIT_MISUSE


if __name__ == "__main__":
    sys.exit(main())

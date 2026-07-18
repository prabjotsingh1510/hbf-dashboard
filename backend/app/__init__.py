"""Dabble Analytics & Executive Reporting System — backend application package.

Built so far: application wiring, configuration, logging, database session management, health
endpoints, error handling (M2); the PostgreSQL model layer (M3); the data-access and ingestion
framework (M4); the Integration SDK (M5); and the Shopify orders ingestion pipeline (M5A–M5B).
Business logic, KPIs, reports, and the dashboard are delivered in later milestones — see
docs/ARCHITECTURE.md and docs/ROADMAP.md.

``__version__`` is the single source of the version reported by ``/``, ``/health``, and
``/version``, and it is what ``Settings.version`` defaults to. Keep it in step with
``pyproject.toml`` and the release tag, or a deployed build cannot be identified.
"""

__version__ = "0.5.0"

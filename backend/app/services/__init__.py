"""Service layer — one sub-package per external platform.

A *service* orchestrates a platform end-to-end for a future milestone (auth, paging, rate limits,
fetch, and handing normalized rows to the ingestion writers). This is folder structure only in the
database-layer milestone: no service is implemented here yet.

Relationship to ``app/ingestion``: ``ingestion`` holds the low-level per-entity raw writers approved
in ARCHITECTURE.md; ``services`` (added by this milestone's brief) is where the higher-level
per-platform orchestration will live. Both are scaffolds today; their split is finalized when the
connector milestones land.
"""

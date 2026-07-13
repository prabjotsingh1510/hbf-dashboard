"""Ingestion layer — one connector per source (fetch -> normalize -> upsert).

Connectors are added in later milestones. By design they only INSERT or UPSERT into the immutable
``raw`` layer; they never mutate historical rows. No source integrations are implemented in the
backend-foundation milestone.
"""

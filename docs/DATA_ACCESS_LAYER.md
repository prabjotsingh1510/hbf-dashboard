# Data Access & Ingestion Layer

**Status:** Implemented in Milestone 4. This is the permanent data-access foundation every connector
(Shopify, Meta, Google, Amazon, Blinkit, FirstCry, Shopflo, BIK) builds on. Connectors contain almost
no database logic — they parse an API into DTOs and hand them to this layer.

## The flow

```
External API
   ↓                     (connector milestone — not built yet)
  DTO        app/dto/          parse + validate the payload, typed boundary object
   ↓
 Mapper      app/mappers/      DTO  <->  ORM model  (+ DTO -> column-dict rows)
   ↓
Repository   app/repositories/ the ONLY code that touches SQLAlchemy models (CRUD/bulk/upsert)
   ↓
Transaction  app/transactions/ owns commit / rollback / savepoints / retries
Manager
   ↓
SQLAlchemy   app/db/           engine, session, models (Milestones 2–3)
   ↓
PostgreSQL
```

No connector talks to SQLAlchemy models directly; it goes through a repository. No repository
commits; the transaction manager does. Sync history is written automatically by the ingestion base
classes.

---

## DTO philosophy (`app/dto`)

A **DTO** is the typed boundary between an external API payload and our ORM models. It is a Pydantic
v2 model, so it validates on construction and (de)serializes for free.

- `BaseDTO` — `from_attributes=True` (build a DTO from an ORM object via `from_model`), `extra="ignore"`
  (external APIs add fields over time; tolerate them), whitespace-stripping, `to_dict`/`to_json`.
- `TimestampDTO` / `AuditDTO` — mirror `TimestampMixin` / `AuditMixin` so those columns round-trip.
- Placeholder DTOs (`ShopifyOrderDTO`, `MetaInsightDTO`, …) reserve the class + inheritance; their
  full field sets are finalized in each connector's milestone.

Rules: DTOs never touch the database, and they contain no business logic. Models never leave the
persistence layer as DTOs.

## Repository pattern (`app/repositories`)

`BaseRepository[ModelT]` is the single home for data-access logic. Subclass it for a typed,
per-model repository, or use `GenericRepository(session, Model)` for ad-hoc access.

- **Reads:** `get_by_id`, `get_by_external_id`, `exists`, `list`, `filter`, `count`, `paginate`.
- **Writes:** `create`, `update`, `delete`, `bulk_insert`, `bulk_update`, `bulk_upsert`.
- **Write methods flush but never commit** — so a whole ingestion batch commits or rolls back
  atomically under the transaction manager.
- **External ids** are first-class: set `external_id_column` on a subclass (or pass `column=`) to use
  `get_by_external_id`. Internal joins always use the BIGINT surrogate key.

### UPSERT framework (`app/repositories/upsert.py`)

Raw ingestion is INSERT/UPSERT-only. An `UpsertSpec` describes how rows conflict:

- `conflict_columns` (a single external id, or a **composite** business key) **or** a named
  `constraint` — exactly one.
- `action` = `DO_UPDATE` (default) or `DO_NOTHING`.
- `update_columns` defaults to "every supplied column except `id`, `created_at`, and the conflict
  columns"; `updated_at` is refreshed automatically. Only columns actually present in the incoming
  rows are updated, so a partial payload never nulls out existing data.

`build_upsert_statement` produces a PostgreSQL `INSERT ... ON CONFLICT`; the repository batches rows.

## Mapper pattern (`app/mappers`)

`BaseMapper[DTOT, ModelT]` centralizes DTO ↔ model translation. A platform mapper implements just
`to_model` and `to_dto`; everything else is inherited:

- `to_models` / `to_dtos` — bulk mapping that **collects per-item failures** into a
  `BulkMappingResult` (or raises `MappingException` when `collect_errors=False`).
- `validate_dto` — a hook run before mapping; override to enforce domain rules.
- `to_rows` — DTO → column-dict rows for the repository's bulk paths, reusing `to_model` so the
  field→column translation lives in exactly one place.

## Transaction flow (`app/transactions`)

`TransactionManager(session)` owns transaction boundaries:

```
with tm.begin():          # top-level transaction; commits on exit, rolls back on error
    repo.bulk_upsert(rows, spec)

with tm.begin():          # outer
    repo.create(a)
    with tm.begin():      # inner -> SAVEPOINT; inner failure rolls back only its own work
        repo.create(b)
```

`begin()` auto-selects a real transaction or a SAVEPOINT based on whether one is already active.
`run_in_transaction(op, retries=N, retry_on=(...))` is the retry hook for transient failures
(deadlocks, serialization errors): it re-runs the unit of work up to `N` times.

## Connector lifecycle (`app/ingestion`)

```
BaseConnector.run()                      # orchestrates one platform
  └── for each BaseIngestionJob:
        job.execute()                    # per entity (orders, campaigns, …)
          ├── recorder.start_run(...)      -> system.etl_runs (RUNNING) + commit
          ├── with tm.begin():
          │     dtos = fetch()             # (connector milestone: API call)
          │     persist(dtos, stats)       # mapper -> repository.bulk_upsert
          ├── recorder.complete_run(...)   -> status SUCCESS + counters + commit
          └── on error: rollback data, recorder.fail_run(...), commit, return FAILED SyncResult
  └── aggregate -> SyncSummary
```

Because the RUNNING marker and the final status commit independently of the data transaction, a
failed data write still leaves an accurate `FAILED` row in `system.etl_runs`. Each job returns a
`SyncResult` (`SyncStatistics`: processed / inserted / updated / skipped / errors); the connector
aggregates them into a `SyncSummary`.

**Sync history is automatic** — every connector writes `system.etl_runs` and `system.api_sync_logs`
through `SyncHistoryRecorder` without any per-connector code.

## Errors (`app/exceptions.py`)

Framework-agnostic hierarchy under `DataAccessError`: `RepositoryException`, `MappingException`,
`ValidationException`, `ConnectorException`, `TransactionException`. Kept separate from
`app/core/exceptions.py` (which renders HTTP responses and imports FastAPI) so the data layer runs in
non-web contexts; if one leaks to an API request, the catch-all handler still returns a 500 envelope.

## Dependency injection

Everything is constructor-injected: a repository takes a `Session`; the transaction manager takes a
`Session`; a job takes a session + `ConnectorConfig` (+ optional recorder); a connector takes a
session + config. The request-scoped `Session` comes from `app/api/deps.py::get_db`. Nothing reaches
for a global.

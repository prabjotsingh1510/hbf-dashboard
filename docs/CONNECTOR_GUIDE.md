# Connector Guide

How to implement a source connector (Shopify, Meta, Google, Amazon, Blinkit, FirstCry, Shopflo, BIK).
The reusable machinery already exists (Milestone 4 — see [DATA_ACCESS_LAYER.md](DATA_ACCESS_LAYER.md));
a connector should contain **almost no database logic**. It parses an API into DTOs and hands them to
the framework.

> The code snippets below are **illustrative** of a future connector milestone. No connector is
> implemented yet; this guide defines the pattern every one must follow.

---

## The flow

```
External API
    ↓        the source's REST/GraphQL API
HTTP Client        app/services/<platform>/     auth · paging · rate limits · retries · timeouts
    ↓        raw JSON
  DTO              app/dto/<platform>.py         validate + type the payload (Pydantic v2)
    ↓        typed DTOs
 Mapper            app/mappers or ingestion/<platform>/   DTO -> model / DTO -> column rows
    ↓        model rows
Repository         app/repositories/             bulk_upsert into the raw table (the only DB caller)
    ↓
Transaction        app/transactions/             one atomic unit of work (commit/rollback/retry)
Manager
    ↓
Database           raw.* tables                  immutable: INSERT / UPSERT only
    ↓
Sync History       system.etl_runs / api_sync_logs   written automatically by BaseIngestionJob
```

---

## Layer responsibilities

### 1. HTTP Client — `app/services/<platform>/client.py`
**Does:** authentication, base URL, pagination, rate-limit handling, retry/backoff, timeouts, and
returning raw response data (dicts). Built on `httpx`. Reads credentials from environment-backed
settings.
**Must not:** know about DTOs, models, or the database. It returns raw payloads and nothing else.

### 2. DTO — `app/dto/<platform>.py`
**Does:** validate and type one payload (subclass `BaseDTO`). `extra="ignore"` absorbs new API fields;
keep the verbatim payload in a `raw_payload` field so nothing is lost.
**Must not:** touch the database or contain business logic. (Placeholder DTOs already exist — extend
them.)

### 3. Mapper — subclass `BaseMapper[DTO, Model]`
**Does:** implement `to_model` and `to_dto` only. Inherit bulk mapping, per-item error collection
(`BulkMappingResult`), the `validate_dto` hook, and `to_rows` (DTO → column-dict rows for bulk upsert).
**Must not:** query or persist. It is pure translation. The field→column mapping lives here and
nowhere else.

### 4. Repository — `GenericRepository(session, RawModel, external_id_column=...)` or a `BaseRepository` subclass
**Does:** the only code that talks to SQLAlchemy models. Use `bulk_upsert(rows, UpsertSpec(...))` to
write raw rows. Flushes, never commits.
**Must not:** be called by anything except the job's `persist`. No business logic.

### 5. Transaction Manager — `TransactionManager(session)`
**Does:** wrap the unit of work so a whole batch commits or rolls back atomically; provides savepoints
and the `run_in_transaction` retry hook. `BaseIngestionJob.execute` already uses it.
**Must not:** be bypassed — repositories rely on it owning commit.

### 6. Database — the `raw.*` tables
**Rule:** raw is immutable. Connectors only INSERT or UPSERT by external id; never UPDATE or DELETE
historical rows. Keep the full `source_payload` for replay.

### 7. Sync History — `SyncHistoryRecorder` (automatic)
Every job records a `system.etl_runs` row (RUNNING → SUCCESS/FAILED with counters) and can log
per-call `system.api_sync_logs`. You get this for free by extending `BaseIngestionJob`; you don't
write history code.

---

## Recipe: add a connector

Suppose we are adding **Shopify orders**.

**1. DTO** — extend the placeholder in `app/dto/shopify.py`:

```python
class ShopifyOrderDTO(BaseDTO):
    shopify_order_id: int
    financial_status: str | None = None
    total_price: Decimal | None = None
    raw_payload: dict[str, Any] | None = None
```

**2. Mapper** — `app/ingestion/shopify/mapper.py`:

```python
class ShopifyOrderMapper(BaseMapper[ShopifyOrderDTO, RawShopifyOrder]):
    def to_model(self, dto: ShopifyOrderDTO) -> RawShopifyOrder:
        return RawShopifyOrder(
            shopify_order_id=dto.shopify_order_id,
            financial_status=dto.financial_status,
            total_price=dto.total_price,
            source_payload=dto.raw_payload,
        )

    def to_dto(self, model: RawShopifyOrder) -> ShopifyOrderDTO:
        return ShopifyOrderDTO.from_model(model)
```

**3. HTTP client** — `app/services/shopify/client.py` (auth, paging, rate limits; returns raw dicts).

**4. Job** — `app/ingestion/shopify/jobs.py`, subclassing `BaseIngestionJob`:

```python
class ShopifyOrdersJob(BaseIngestionJob[ShopifyOrderDTO]):
    entity = "orders"

    def __init__(self, session, config, client):
        super().__init__(session, config)
        self._client = client
        self._mapper = ShopifyOrderMapper()
        self._repo = GenericRepository(
            session, RawShopifyOrder, external_id_column="shopify_order_id"
        )

    def fetch(self) -> Iterable[ShopifyOrderDTO]:
        for payload in self._client.iter_orders():          # HTTP + paging live in the client
            yield ShopifyOrderDTO.model_validate(payload)

    def persist(self, dtos, statistics) -> None:
        rows = self._mapper.to_rows(dtos)                    # DTO -> column dicts
        spec = UpsertSpec(conflict_columns=("shopify_order_id",))
        affected = self._repo.bulk_upsert(rows, spec, batch_size=self.config.batch_size)
        statistics.add_inserted(affected)
```

**5. Connector** — `app/ingestion/shopify/connector.py`, subclassing `BaseConnector`:

```python
class ShopifyConnector(BaseConnector):
    def __init__(self, session, config, client):
        super().__init__(session, config)
        self._client = client

    @property
    def name(self) -> str:
        return "Shopify"

    def build_jobs(self):
        return [ShopifyOrdersJob(self.session, self.config, self._client)]  # + products, customers, …
```

**6. Run it** (from a scheduled job or an admin endpoint, later milestones):

```python
summary = ShopifyConnector(session, ConnectorConfig(source="shopify"), client).run()
```

---

## What the framework gives you for free

- **Transactions** — `fetch → persist` runs inside `TransactionManager.begin()`; a failure rolls back
  the batch.
- **UPSERT** — composite keys, conflict resolution, batching, `updated_at` refresh.
- **Sync history** — `system.etl_runs` + `system.api_sync_logs` written automatically; a failed data
  write still leaves an accurate `FAILED` run because history commits separately.
- **Error handling** — raise `ConnectorException` / `MappingException` / `RepositoryException`; the
  job captures them into a `SyncResult` and keeps the run's history correct.
- **Aggregation** — `BaseConnector.run()` returns a `SyncSummary` across all entity jobs.

---

## Rules checklist

- [ ] HTTP/auth/paging live in the **client**, not the job.
- [ ] The payload is validated into a **DTO** before anything else.
- [ ] Field→column translation lives **only** in the mapper.
- [ ] Only the **repository** touches SQLAlchemy models; only `persist` calls it.
- [ ] Writes are **UPSERT by external id** into `raw.*`; never UPDATE/DELETE.
- [ ] The job **subclasses `BaseIngestionJob`** so history + transactions are automatic.
- [ ] No business logic anywhere in the connector — cleaning/KPIs belong to later layers.
- [ ] Secrets come from environment settings, never hardcoded or committed.

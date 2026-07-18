# Shopify Infrastructure

The complete Shopify connector infrastructure, built on the [Integration SDK](INTEGRATION_SDK.md).
It prepares everything needed to authenticate and sync Shopify **without** doing so: no live requests,
no credentials required, no persistence, no DTO mapping. A **dry run** over bundled mock payloads
proves the whole read path. This is the canonical reference implementation for every future connector.

> Milestone 5A — infrastructure only: this document covers the read path up to the dry run. The first
> real sync (persisting to the `raw` layer) landed in Milestone 5B and is documented in
> [CONNECTOR_GUIDE.md](CONNECTOR_GUIDE.md) and ADR-021; the layers below are what it is built on.

---

## Architecture

```
Shopify
  ↓
Authentication      auth.py        X-Shopify-Access-Token header (+ OAuth placeholder)
  ↓
REST Client         client.py      GET-only wrapper over the SDK BaseHTTPClient
  ↓
Endpoint Registry   endpoints.py   single source of versioned Admin API paths
  ↓
Pagination          paginator.py   Shopify Link-header cursor pagination + dry-run simulation
  ↓
Retry               retry.py       429 + 5xx, exponential backoff (SDK RetryPolicy, Shopify-tuned)
  ↓
Response Validation validator.py   status / JSON / envelope / Shopify error body
  ↓
Dry Run             dry_run.py     read mock JSON → validate → metrics → STOP
  ↓
Sync Orchestrator   orchestrator.py  validate_* + run_dry (run_full/incremental/resume reserved)
  ↓
Metrics             metrics.py     api calls · pages · latency · retries · records · bytes · errors
  ↓
Connector Health    health.py      healthy / degraded / unhealthy + signals
```

## Folder tree

```
app/integrations/shopify/
├── __init__.py         public API
├── config.py           ShopifyConfig (env-driven)
├── auth.py             ShopifyTokenAuth, header builder, token validation, OAuth placeholder
├── client.py           ShopifyClient (GET only)
├── endpoints.py        ShopifyEndpoints registry + ShopifyResource enum
├── paginator.py        ShopifyCursorPaginator + parse_next_link
├── retry.py            Shopify retry config/policy factories
├── validator.py        ShopifyResponseValidator
├── metrics.py          ShopifyMetrics
├── health.py           ConnectorHealth, HealthStatus, check_health
├── dry_run.py          DryRunner, DryRunResult
├── orchestrator.py     ShopifyOrchestrator
├── exceptions.py       Shopify exception hierarchy
└── mock/               sample_{orders,products,customers,refunds,transactions}.json
```

## Configuration

`ShopifyConfig` (Pydantic settings, `SHOPIFY_` prefix) — strongly typed and env-driven:

| Field | Env | Notes |
|---|---|---|
| `store` | `SHOPIFY_STORE` | subdomain; a full URL or `*.myshopify.com` is normalized to the slug |
| `api_version` | `SHOPIFY_API_VERSION` | validated `YYYY-MM`; default `2024-01` |
| `access_token` | `SHOPIFY_ACCESS_TOKEN` | **optional** — an empty placeholder is allowed in this milestone |
| `timeout` / `rate_limit` / `retry` | — | SDK sub-configs (rate limit defaults to ~2 req/s, bucket 40) |
| `dry_run` | — | defaults to `True` (safe) |

`base_url` → `https://<store>.myshopify.com`; `to_integration_config()` builds the SDK config the
client uses. **The token is never required** and no live request is made to validate it.

## Authentication

Shopify authenticates with the access token in the **`X-Shopify-Access-Token`** header (a token/bearer
scheme using Shopify's own header, not `Authorization: Bearer`). `ShopifyTokenAuth` applies it (and
adds no header when the token is absent, so dry-run works). `validate_token` checks presence;
`ShopifyOAuthPlaceholder` reserves the public-app OAuth seam (raises until implemented).

## Pagination

Shopify REST paginates via a `Link: <…?page_info=…>; rel="next"` header. `ShopifyCursorPaginator`
follows the `rel="next"` URL until it is absent, guarding against a non-advancing cursor
(`PaginationError`). It offers `pages()` (page responses), `records()` (flattened items), and
`simulate_pages()` for dry-run chunking with no HTTP.

## Retry

The retry *mechanism* is the SDK's (`BaseHTTPClient` + `RetryPolicy`): a bounded number of attempts,
exponential backoff with full jitter, `Retry-After` handling, and retry metrics/logging.
`shopify/retry.py` only supplies the Shopify defaults — retry **429 and 5xx** — so nothing is
reimplemented. Exhausted retries surface as `RateLimitError` (429) or `RetryLimitExceeded`.

## Response validation

`ShopifyResponseValidator` reuses the SDK validator for status + JSON, then enforces Shopify specifics:
a `{"errors": …}` body → `InvalidResponseError`, and the expected `{"<resource>": [ … ]}` envelope.
Empty or malformed payloads raise typed errors. The same `validate_payload` is used to validate mock
JSON in the dry run.

## Dry run

The heart of this milestone. `DryRunner.run()`:

```
for each resource (orders, products, customers, refunds, transactions):
    read mock/sample_<resource>.json   →   validate envelope   →   count records   →   record metrics
STOP  (never map DTOs, never call repositories, never write the database)
```

`ShopifyOrchestrator.run_dry()` validates configuration first, runs the dry run, and attaches a health
report. Example output: 9 records across 5 resources, with metrics and a `degraded` health (the only
warning being the absent token, which is expected now).

## Metrics

`ShopifyMetrics` collects, per run: **api_calls, pages, retries, records_downloaded, bytes_downloaded,
errors, total latency, and wall-clock duration**. It can fold in the SDK client's `RequestMetrics`
(`merge_request_metrics`). These are designed to feed sync history in a later milestone.

## Connector health

`check_health(config)` returns a `ConnectorHealth`: a rolled-up status (**healthy / degraded /
unhealthy**), plus `configuration_valid`, `authentication_configured`, `dry_run_enabled`, `warnings`,
`errors`, and `last_validation`. No token → *degraded* (warning); no store → *unhealthy* (error);
dry-run disabled → *degraded*.

## Exceptions

All root at the SDK's `IntegrationError` (→ `ConnectorException`): `ShopifyError` (base),
`ConfigurationError`, `AuthenticationError`, `PaginationError`, `InvalidResponseError`, `RateLimitError`
(carries `retry_after`), `RetryLimitExceeded` (carries `attempts`).

## Testing

67 tests (98% coverage) using bundled mock payloads and `httpx.MockTransport` — no real API, no
credentials, no Shopify account. Every layer is covered: config, auth, endpoints, retry, validator,
metrics, health, client (success + 401/404/429/503 paths), pagination (link-following, max pages,
non-advancing guard, simulation), dry run, and orchestrator.

## Future roadmap

- **Ingestion — done (M5B–M5D).** `ShopifyClient` + `ShopifyCursorPaginator` are wired into
  `ShopifyStreamingJob` (an additive extension of the M4 `BaseIngestionJob` — ADR-021), Shopify DTOs are
  mapped by `app/mappers/shopify.py`, and rows are UPSERTed into `raw_shopify_*` through the repository
  layer with sync history written automatically. All seven entities are live — orders, products,
  collections, inventory (dated snapshot, ADR-022), customers, refunds and transactions — run in
  dependency order by `ShopifyConnector` and driven by `backend/scripts/shopify_sync.py`
  (health / dry-run / limited / historical / resume).
  `ShopifyOrchestrator.run_full` / `run_incremental` / `resume` remain reserved; the connector and CLI
  now cover those paths.
- **OAuth:** implement `ShopifyOAuthPlaceholder` for public apps.
- **GraphQL / ShopifyQL:** activate the reserved endpoints for metrics not available on REST.
- **Other connectors:** Meta, Google, Amazon, Blinkit, FirstCry follow this exact shape.

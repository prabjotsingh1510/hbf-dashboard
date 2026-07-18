# Meta Ads Infrastructure

The Meta Ads connector infrastructure, built on the [Integration SDK](INTEGRATION_SDK.md). It prepares
everything needed to authenticate and sync Meta **without** doing so: no live requests, no credentials
required, no persistence, no DTO mapping. A **dry run** over bundled mock payloads proves the whole
read path.

> **Milestone 7A — infrastructure only.** This is the Meta equivalent of Shopify's 5A. The first real
> sync (persisting to the `raw` layer) is a later milestone. Its purpose is to **validate that the
> Integration SDK is connector-agnostic**: the same SDK, retry, pagination, metrics, and health
> machinery that Shopify uses, driven by a platform whose API looks nothing like Shopify's.

---

## Why this milestone exists

Shopify was the first connector, so its infrastructure and the SDK were built together — it is hard to
tell which parts are genuinely reusable and which quietly assumed "Shopify". Meta is the control
experiment. If the SDK is really connector-agnostic, a second, structurally different platform should
drop in by writing only the platform-specific pieces and reusing everything else.

It does. Here is where the two platforms genuinely differ, and where they are identical:

| Concern | Shopify | Meta | Shared? |
|---|---|---|---|
| Base URL | `https://<store>.myshopify.com` | `https://graph.facebook.com/<version>` | config only |
| Auth | `X-Shopify-Access-Token` header | `Authorization: Bearer <token>` (SDK `BearerTokenAuth`) | SDK strategy |
| Path shape | fixed REST paths (`/orders.json`) | account edges (`act_<id>/campaigns`) | endpoints only |
| List envelope | `{"<resource>": [...]}` | `{"data": [...], "paging": {...}}` | validator only |
| Pagination | `Link: …; rel="next"` header | `paging.next` body field | paginator only |
| HTTP client | `BaseHTTPClient` | `BaseHTTPClient` | **100% shared** |
| Retry / backoff / jitter | SDK `RetryPolicy` | SDK `RetryPolicy` | **100% shared** |
| Rate limiting | SDK token bucket | SDK token bucket | **100% shared** |
| Metrics | `RequestMetrics` + run wrapper | `RequestMetrics` + run wrapper | SDK + thin wrapper |

Everything in the last column that says "only" is a small file. Everything that says "shared" is the
SDK, reused verbatim. That is the result the milestone set out to prove.

## Architecture

```
Meta Graph API
  ↓
Authentication      auth.py        Authorization: Bearer (SDK BearerTokenAuth) + OAuth placeholder
  ↓
Graph Client        client.py      GET-only wrapper over the SDK BaseHTTPClient
  ↓
Endpoint Registry   endpoints.py   account-edge paths + default field selections
  ↓
Pagination          paginator.py   paging.next cursor following + dry-run simulation
  ↓
Retry               retry.py       429 + 5xx, exponential backoff (SDK RetryPolicy, Meta-tuned)
  ↓
Response Validation validator.py   status / JSON / data envelope / Meta error + rate-limit codes
  ↓
Dry Run             dry_run.py     read mock JSON → validate → metrics → STOP
  ↓
Orchestrator        orchestrator.py  validate_* + run_dry (run_full/incremental/resume reserved)
  ↓
Metrics             metrics.py     api calls · pages · records · bytes · errors · latency · duration
  ↓
Connector Health    health.py      healthy / degraded / unhealthy + signals
```

## Folder tree

```
app/integrations/meta/
├── __init__.py         public API
├── config.py           MetaConfig (env-driven; account_id, api_version, token, app_id/secret reserved)
├── auth.py             bearer strategy, header builder, token validation, OAuth placeholder
├── client.py           MetaClient (GET only)
├── endpoints.py        MetaEndpoints registry + MetaResource enum + default field selections
├── paginator.py        MetaCursorPaginator (follows paging.next)
├── retry.py            Meta retry config/policy factories
├── validator.py        MetaResponseValidator (data envelope, error bodies, next_cursor)
├── metrics.py          MetaMetrics
├── health.py           ConnectorHealth, HealthStatus, check_health
├── dry_run.py          DryRunner, DryRunResult
├── orchestrator.py     MetaOrchestrator
├── exceptions.py       Meta exception hierarchy
├── verify.py           verification / dry-run CLI
└── mock/               sample_{campaigns,adsets,ads,insights}.json
```

## Flow diagram (dry run)

```
MetaConfig (env: META_*)                        no token required
      │
      ▼
MetaOrchestrator.run_dry()
      │  validate_configuration()               account id present, https base url
      ▼
DryRunner.run()
      │  for each resource in {campaigns, adsets, ads, insights}:
      │      read mock/sample_<resource>.json
      │      MetaResponseValidator.validate_payload()   → data envelope check
      │      MetaResponseValidator.next_cursor()        → paging shape check (no follow)
      │      record metrics (call · page · records · bytes)
      │  STOP — never map DTOs, never call a repository, never write the database
      ▼
attach ConnectorHealth  → { healthy | degraded | unhealthy }
```

## Configuration

`MetaConfig` (Pydantic settings, `META_` prefix):

| Field | Env | Notes |
|---|---|---|
| `account_id` | `META_ACCOUNT_ID` | digits only; `act_` is added when building edges. `act_123`/`123` both accepted |
| `api_version` | `META_API_VERSION` | validated `vNN.N`; default `v19.0` |
| `access_token` | `META_ACCESS_TOKEN` | **optional** in this milestone (dry-run works without it) |
| `app_id` / `app_secret` | `META_APP_ID` / `META_APP_SECRET` | **reserved** for the future OAuth / system-user flow; not used to sign requests |
| `dry_run` | — | defaults to `True` (safe) |

`base_url` → `https://graph.facebook.com/<version>`; `account_edge` → `act_<id>`;
`to_integration_config()` builds the SDK config the client uses. **The token is never required** and no
live request is made to validate it. Credentials come only from `.env` — nothing is hardcoded and no
token value is ever printed.

## Authentication

Meta's Graph API accepts the access token as `Authorization: Bearer <token>`. `build_auth_strategy`
returns the SDK's `BearerTokenAuth` when a token is present and `NoAuth` when it is absent (so dry-run
works). `validate_token` checks presence; `MetaOAuthPlaceholder` reserves the public-app / system-user
OAuth seam (raises until implemented) — that is where `app_id` / `app_secret` will be used.

## Resources

Four Marketing API edges: **campaigns, ad sets, ads, insights**. Each has a declared default field
selection in `endpoints.py`, because on the Graph API you get only the fields you ask for. Lead Ads and
the Conversions API are explicitly out of scope.

## Pagination

Meta paginates with a `paging.next` field holding an absolute URL that already carries the `after`
cursor and the original query. `MetaCursorPaginator` follows it until absent, guarding against a
non-advancing cursor (`PaginationError`) — the same contract as `ShopifyCursorPaginator`, differing
only in where the next link lives (a body field, not a header).

## Response validation

`MetaResponseValidator` reuses the SDK validator for status + JSON, then enforces Meta specifics: the
`{"data": [...]}` envelope, `{"error": {...}}` bodies, and Meta's rate-limit **error codes** (4, 17,
32, 613) which arrive inside a non-429 body. HTTP 401/403 → `AuthenticationError`; 429 →
`RateLimitError` (carrying `retry_after` and the `X-App-Usage` percentage). The same `validate_payload`
validates mock JSON in the dry run.

## Retry & rate limiting

Both are the SDK's, unchanged. `retry.py` supplies only Meta's defaults — retry **429 and 5xx** with
exponential backoff and full jitter, honouring `Retry-After`. Rate limiting is the SDK token bucket,
configured conservatively (5 req/s, burst 20) because Meta's limit is usage-based rather than a fixed
quota.

## Health & CLI

`check_health(config)` returns a rolled-up status plus signals: no account id → **unhealthy** (error);
no token → **degraded** (warning); dry-run disabled → **degraded**. The CLI:

```bash
python -m app.integrations.meta.verify              # verification pass
python -m app.integrations.meta.verify --dry-run    # dry-run report
```

Both are read-only, make no live call, and write nothing. Exit code is `0` only when health is
`healthy`; before an account id and token are configured it reports the "not ready yet" state and exits
`1` — expected, not a failure.

## Testing

98 tests, **99% line coverage**, using `httpx.MockTransport` — no real API, no credentials, no Meta
account. Every layer is covered: config normalisation/validation, auth (bearer + no-auth + placeholder),
endpoints, retry, validator (data envelope, error bodies, rate-limit codes, app-usage header),
metrics, health (all three states), client (success + 401/403/429/5xx/400 translation), pagination
(follow, max-pages, non-advancing guard, simulation, malformed-body guard), dry run, orchestrator, and
the verify CLI.

> Coverage was measured with `coverage.py` (a dev-only tool, added to the local venv for measurement;
> not a runtime dependency). Run: `coverage run --source=app.integrations.meta -m pytest
> tests/integrations/meta && coverage report`.

## Known limitations

- **Ad sets and ads have no persistence tables.** `raw_meta_adsets` / `raw_meta_ads` were deferred by
  ADR-018; only `raw_meta_campaigns` and `raw_meta_insights_daily` exist. The dry run reads and
  validates all four resources (they are real edges), but a **future** persistence milestone will need
  those two tables added before ad-set/ad rows can be written. This is a schema decision, flagged here
  and deferred — not acted on in 7A.
- **`*_insights_period` is not implemented.** `ARCHITECTURE.md §9.2` calls for both daily and
  period-total insight pulls to avoid attribution-window drift; this milestone reads daily insights
  only. The period pull is a future addition.
- **No live sync.** `run_full` / `run_incremental` / `resume` are reserved and raise
  `NotImplementedError`, exactly as Shopify's did at 5A.
- **App-usage throttling is diagnostic only.** `X-App-Usage` is surfaced on `RateLimitError` but not
  yet used to pace requests pre-emptively; the SDK's reactive 429 retry handles throttling for now.

## Future roadmap

- **First real sync (next milestone):** wire `MetaClient` + `MetaCursorPaginator` into the M4 ingestion
  framework, map Meta DTOs via a mapper, and UPSERT into `raw_meta_*` through the repository layer —
  the same shape as Shopify's `ShopifyStreamingJob`. Requires the ad-set/ad tables above first.
- **Period insights** for KPI totals (`*_insights_period`).
- **OAuth / system-user tokens** via `MetaOAuthPlaceholder`.
- **Google Ads** follows this exact shape (7B), completing the ad-platform connectors.

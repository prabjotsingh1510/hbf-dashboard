# Integration SDK

The reusable HTTP toolkit every platform connector uses (Shopify, Meta, Google, Amazon, Blinkit,
FirstCry, Shopflo, BIK). A connector composes these pieces and adds only platform specifics (base URL,
auth, endpoints, pagination shape). **No HTTP logic is ever duplicated in a connector.**

```
External Platform
      ↓
Integration SDK      app/integrations/     ← this document
      ↓
     DTO → Mapper → Repository → Transaction Manager → Database   (see DATA_ACCESS_LAYER.md)
```

Everything here is synchronous (matches the stack), fully dependency-injected, and testable with **no
network** — an `httpx.MockTransport` is injected in tests.

---

## Package layout

```
app/integrations/
├── base/         BaseHTTPClient — the orchestrator
├── http/         ResponseValidator (status/JSON/empty/unexpected payloads)
├── auth/         AuthStrategy + ApiKey / Bearer / Header / OAuth-placeholder / NoAuth
├── retry/        RetryPolicy + exponential backoff with jitter
├── ratelimit/    TokenBucket + RateLimiter (sleep strategy, retry-after, override hook)
├── pagination/   Cursor / Offset / PageNumber paginators + automatic item iterators
├── exceptions/   IntegrationError hierarchy + HTTP→exception translation
├── metrics/      RequestMetrics (requests/failures/retries/latency/bytes/pages)
├── utils/        request & correlation ids, header redaction
└── config.py     IntegrationConfig · RetryConfig · RateLimitConfig · TimeoutConfig
```

---

## HTTP Client

`BaseHTTPClient(config, *, auth=…, transport=…, retry_policy=…, rate_limiter=…, validator=…,
metrics=…, clock=…, sleep=…)` — every collaborator is injectable.

- **Verbs:** `get` / `post` / `put` / `patch` / `delete`, all delegating to `request(method, path, …)`.
- **Per request it:** applies auth headers, assigns a unique `X-Request-ID` and a shared
  `X-Correlation-ID`, waits on the rate limiter, sends via `httpx`, retries with backoff, honors
  `Retry-After`, records metrics, logs a structured line, validates the status, and returns the
  `httpx.Response`. `parse_json(response)` reads the body safely.
- **Automatic:** timeouts (from `TimeoutConfig`), default headers + `User-Agent`, JSON parsing,
  request/correlation ids, structured logging (secrets are never logged; `utils.redact_headers`
  masks sensitive headers if you ever log them).

## Authentication

Strategies implement `AuthStrategy.apply(headers)` and are applied on **every** request (so future
token refresh can hook in):

| Strategy | Effect |
|---|---|
| `ApiKeyAuth(key, header_name="X-API-Key")` | sets the API key header |
| `BearerTokenAuth(token)` | `Authorization: Bearer <token>` |
| `HeaderAuth({...})` | attaches arbitrary fixed headers |
| `NoAuth()` | no-op (public endpoints / tests) |
| `OAuth2ClientCredentialsAuth(...)` | **placeholder** — applies a supplied token; `refresh()` is reserved for the connector that needs it |

## Retry

`RetryConfig` → `RetryPolicy` decides *whether* and *how long*:

- **Retryable statuses:** `{429, 500, 502, 503, 504}` (configurable).
- **Retryable exceptions:** `httpx.TimeoutException`, `httpx.TransportError` (connect/read/network).
- **Attempts:** `max_retries` retries *after* the first attempt.
- **Backoff:** `backoff_factor * 2**(attempt-1)`, capped at `max_backoff`, with **full jitter**
  (`compute_backoff`, `rng` injectable for deterministic tests) to avoid thundering herds.
- **Retry-After:** honored when present (and capped at `max_backoff`).

## Rate limiting

`RateLimitConfig` → `RateLimiter` (disabled by default):

- **Token bucket** — refills at `rate`/sec up to `capacity` (burst); `acquire()` sleeps only when
  empty. Clock and sleep are injectable, so it's fully testable without real time.
- **Retry-after** — `wait_for_retry_after(seconds)` is the sleep strategy for 429 responses.
- **Override hook** — subclass `RateLimiter` (or `TokenBucket`) for a platform's own scheme (e.g.
  Shopify's leaky bucket) without touching the client.

## Pagination

Paginators drive the client through pages; the *shape* is the class, the "how to read next/items" is a
small callable you pass in:

| Paginator | Advances by | Stops when |
|---|---|---|
| `CursorPaginator` | a next cursor from each page | the cursor is falsy |
| `OffsetPaginator` | `offset += page_size` | a page returns fewer than `page_size` items |
| `PageNumberPaginator` | `page += 1` | a page returns fewer than `page_size` items |

All support `max_pages` and expose `pages(...)` (page responses) and `items(..., extract_items=…)`
(an **automatic iterator** flattening pages into items). Each page increments
`client.metrics.pages_retrieved`.

## Response validation & error translation

`ResponseValidator` separates status validation from JSON parsing (empty body → `None`; malformed
JSON → `ResponseValidationException`). Non-2xx responses (after retries) and transport failures are
translated into the SDK exception hierarchy, all rooted at Milestone 4's `ConnectorException`:

| Situation | Exception |
|---|---|
| 401 / 403 | `AuthenticationException` |
| 429 (not retried, or retries exhausted) | `RateLimitException` (with `retry_after`) |
| Retryable status/exception, retries exhausted | `RetryException` (with `attempts`) |
| Timeout (not retried) | `TimeoutException` |
| Other non-2xx | `IntegrationError` (with `status_code`) |
| Bad/empty/unexpected body | `ResponseValidationException` |

Every SDK error carries `status_code`, `request_id`, `method`, and `url` for logging and sync history.

## Metrics

`RequestMetrics` accumulates `requests`, `failures`, `retries`, `total/average latency`,
`bytes_downloaded`, and `pages_retrieved`. Read `client.metrics` after a run and fold it into
`SyncStatistics` / `system.api_sync_logs` (that wiring lands with each connector).

## Lifecycle

**Request lifecycle** (inside `request`):

```
build headers (auth + ids) → rate-limit acquire → send
   ├─ transport error → retryable & attempts left? → backoff sleep → retry
   │                     else → TimeoutException / RetryException / IntegrationError
   └─ response → record metrics + log
        ├─ 2xx → return response
        ├─ retryable status & attempts left → (Retry-After or backoff) sleep → retry
        └─ else → RateLimitException / RetryException / AuthenticationException / IntegrationError
```

**Client lifecycle:** `BaseHTTPClient` is a context manager (`with BaseHTTPClient(...) as client:`)
that closes the underlying `httpx.Client` it created; an injected client/transport is left to the
caller. A `correlation_id` is created per client and shared by all its requests.

## Testing

All SDK tests inject `httpx.MockTransport` (a handler mapping requests → responses) and a fake
`sleep`, so retries, rate limits, and pagination are exercised instantly and deterministically — no
real APIs, no real waiting. See `tests/integrations/`.

## Using it from a connector

See [CONNECTOR_GUIDE.md](CONNECTOR_GUIDE.md). In short: build an `IntegrationConfig`, pick an
`AuthStrategy`, construct a `BaseHTTPClient`, and use a paginator to iterate the API — then hand the
parsed payloads to your DTOs / mapper / repository.

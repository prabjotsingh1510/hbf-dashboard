"""Integration SDK — the reusable HTTP toolkit every platform connector builds on.

Provides a robust base HTTP client with pluggable authentication, retry/backoff, rate limiting,
pagination, response validation, metrics, and error translation. No platform-specific logic and no
real API calls live here — connectors compose these pieces (see docs/INTEGRATION_SDK.md).
"""

from app.integrations.auth import (
    ApiKeyAuth,
    AuthStrategy,
    BearerTokenAuth,
    HeaderAuth,
    NoAuth,
    OAuth2ClientCredentialsAuth,
)
from app.integrations.base import BaseHTTPClient
from app.integrations.config import (
    IntegrationConfig,
    RateLimitConfig,
    RetryConfig,
    TimeoutConfig,
)
from app.integrations.exceptions import (
    AuthenticationException,
    IntegrationError,
    RateLimitException,
    ResponseValidationException,
    RetryException,
    TimeoutException,
)
from app.integrations.http import ResponseValidator
from app.integrations.metrics import RequestMetrics
from app.integrations.pagination import (
    CursorPaginator,
    OffsetPaginator,
    PageNumberPaginator,
    Paginator,
)
from app.integrations.ratelimit import RateLimiter, TokenBucket
from app.integrations.retry import RetryPolicy, compute_backoff

__all__ = [
    "ApiKeyAuth",
    "AuthStrategy",
    "AuthenticationException",
    "BaseHTTPClient",
    "BearerTokenAuth",
    "CursorPaginator",
    "HeaderAuth",
    "IntegrationConfig",
    "IntegrationError",
    "NoAuth",
    "OAuth2ClientCredentialsAuth",
    "OffsetPaginator",
    "PageNumberPaginator",
    "Paginator",
    "RateLimitConfig",
    "RateLimitException",
    "RateLimiter",
    "RequestMetrics",
    "ResponseValidationException",
    "ResponseValidator",
    "RetryConfig",
    "RetryException",
    "RetryPolicy",
    "TimeoutConfig",
    "TimeoutException",
    "TokenBucket",
    "compute_backoff",
]

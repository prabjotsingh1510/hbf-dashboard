"""Meta Ads integration infrastructure (built on the Integration SDK).

Everything needed to authenticate and sync Meta Ads **except** the live sync itself: configuration,
auth, a read-only Graph API client, an endpoint registry, cursor pagination, retry/validation (via the
SDK), metrics, connector health, and a dry-run runner over bundled mock payloads. No real API call, no
persistence, no DTO mapping.

Deliberately the same shape as ``app/integrations/shopify`` — this milestone exists to prove the
Integration SDK is connector-agnostic. The genuine differences (Graph edges vs REST paths, a ``data``
envelope vs a per-resource key, ``paging.next`` vs a ``Link`` header, bearer vs a custom header) are
confined to config/endpoints/validator/auth; everything else is SDK reuse. See
docs/META_INFRASTRUCTURE.md.
"""

from app.integrations.meta.auth import (
    MetaOAuthPlaceholder,
    build_auth_headers,
    build_auth_strategy,
    validate_token,
)
from app.integrations.meta.client import MetaClient
from app.integrations.meta.config import MetaConfig
from app.integrations.meta.dry_run import DryRunner, DryRunResult
from app.integrations.meta.endpoints import MetaEndpoints, MetaResource
from app.integrations.meta.exceptions import (
    AuthenticationError,
    ConfigurationError,
    InvalidResponseError,
    MetaError,
    PaginationError,
    RateLimitError,
    RetryLimitExceeded,
)
from app.integrations.meta.health import ConnectorHealth, HealthStatus, check_health
from app.integrations.meta.metrics import MetaMetrics
from app.integrations.meta.orchestrator import MetaOrchestrator
from app.integrations.meta.paginator import MetaCursorPaginator
from app.integrations.meta.retry import build_meta_retry_config, build_meta_retry_policy
from app.integrations.meta.validator import MetaResponseValidator

__all__ = [
    "AuthenticationError",
    "ConfigurationError",
    "ConnectorHealth",
    "DryRunResult",
    "DryRunner",
    "HealthStatus",
    "InvalidResponseError",
    "MetaClient",
    "MetaConfig",
    "MetaCursorPaginator",
    "MetaEndpoints",
    "MetaError",
    "MetaMetrics",
    "MetaOAuthPlaceholder",
    "MetaOrchestrator",
    "MetaResource",
    "MetaResponseValidator",
    "PaginationError",
    "RateLimitError",
    "RetryLimitExceeded",
    "build_auth_headers",
    "build_auth_strategy",
    "build_meta_retry_config",
    "build_meta_retry_policy",
    "check_health",
    "validate_token",
]

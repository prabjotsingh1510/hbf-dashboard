"""Shopify integration infrastructure (built on the Integration SDK).

Everything needed to authenticate and sync Shopify **except** the live sync itself: configuration,
auth, a read-only REST client, an endpoint registry, cursor pagination, retry/validation (via the
SDK), metrics, connector health, and a dry-run runner over bundled mock payloads. No real API call,
no persistence, no DTO mapping. This is the canonical reference implementation for future connectors —
see docs/SHOPIFY_INFRASTRUCTURE.md.
"""

from app.integrations.shopify.auth import (
    ShopifyOAuthPlaceholder,
    ShopifyTokenAuth,
    build_auth_headers,
    validate_token,
)
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.config import ShopifyConfig
from app.integrations.shopify.dry_run import DryRunner, DryRunResult
from app.integrations.shopify.endpoints import ShopifyEndpoints, ShopifyResource
from app.integrations.shopify.exceptions import (
    AuthenticationError,
    ConfigurationError,
    InvalidResponseError,
    PaginationError,
    RateLimitError,
    RetryLimitExceeded,
    ShopifyError,
)
from app.integrations.shopify.health import ConnectorHealth, HealthStatus, check_health
from app.integrations.shopify.metrics import ShopifyMetrics
from app.integrations.shopify.orchestrator import ShopifyOrchestrator
from app.integrations.shopify.paginator import ShopifyCursorPaginator, parse_next_link
from app.integrations.shopify.retry import build_shopify_retry_config, build_shopify_retry_policy
from app.integrations.shopify.validator import ShopifyResponseValidator

__all__ = [
    "AuthenticationError",
    "ConfigurationError",
    "ConnectorHealth",
    "DryRunResult",
    "DryRunner",
    "HealthStatus",
    "InvalidResponseError",
    "PaginationError",
    "RateLimitError",
    "RetryLimitExceeded",
    "ShopifyClient",
    "ShopifyConfig",
    "ShopifyCursorPaginator",
    "ShopifyEndpoints",
    "ShopifyError",
    "ShopifyMetrics",
    "ShopifyOAuthPlaceholder",
    "ShopifyOrchestrator",
    "ShopifyResource",
    "ShopifyResponseValidator",
    "ShopifyTokenAuth",
    "build_auth_headers",
    "build_shopify_retry_config",
    "build_shopify_retry_policy",
    "check_health",
    "parse_next_link",
    "validate_token",
]

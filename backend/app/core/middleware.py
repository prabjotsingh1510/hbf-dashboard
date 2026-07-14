"""Request-context middleware.

Assigns every inbound request a request id (and a correlation id, taken from the incoming header or
derived from the request id), binds them to the Loguru context so every log line during the request
carries them, logs a one-line request summary, and echoes both ids back as response headers. Reuses
the Integration SDK's id header names so inbound and outbound requests share one convention.
"""

from __future__ import annotations

import time

from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.integrations.utils.ids import (
    CORRELATION_ID_HEADER,
    REQUEST_ID_HEADER,
    new_request_id,
)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach request/correlation ids and structured request logging to every request."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or new_request_id()
        correlation_id = request.headers.get(CORRELATION_ID_HEADER) or request_id

        with logger.contextualize(request_id=request_id, correlation_id=correlation_id):
            started = time.perf_counter()
            try:
                response = await call_next(request)
            except Exception:
                elapsed_ms = (time.perf_counter() - started) * 1000
                logger.exception(
                    "{} {} raised after {:.1f}ms", request.method, request.url.path, elapsed_ms
                )
                raise
            elapsed_ms = (time.perf_counter() - started) * 1000
            logger.info(
                "{} {} -> {} ({:.1f}ms)",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
            )

        response.headers[REQUEST_ID_HEADER] = request_id
        response.headers[CORRELATION_ID_HEADER] = correlation_id
        return response

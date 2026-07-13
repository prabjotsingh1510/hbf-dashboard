"""Application exceptions and centralized exception handlers.

Defines a small hierarchy of expected application errors and registers handlers that convert
exceptions — expected or not — into the standard :class:`~app.schemas.errors.ErrorResponse`
envelope. Unexpected errors are logged with a traceback and reported generically so internal
details never leak to clients.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.errors import ErrorDetail, ErrorResponse


class AppError(Exception):
    """Base class for expected, handled application errors.

    Subclasses set :attr:`status_code`, :attr:`error_type`, and :attr:`default_message`. Instances
    may override the message, attach structured ``detail``, or override the status code per-raise.
    """

    status_code: int = 500
    error_type: str = "app_error"
    default_message: str = "An unexpected error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        detail: Any | None = None,
        status_code: int | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class ServiceUnavailableError(AppError):
    """A required downstream dependency (e.g. the database) is unavailable."""

    status_code = 503
    error_type = "service_unavailable"
    default_message = "A required downstream service is unavailable."


def _error_response(
    *,
    status_code: int,
    error_type: str,
    message: str,
    detail: Any | None = None,
) -> JSONResponse:
    """Build a JSONResponse carrying the standard error envelope."""
    payload = ErrorResponse(error=ErrorDetail(type=error_type, message=message, detail=detail))
    return JSONResponse(status_code=status_code, content=jsonable_encoder(payload))


def register_exception_handlers(app: FastAPI) -> None:
    """Register application-wide exception handlers on ``app``.

    Handlers are ordered from most specific to most general. Every response uses the same envelope
    so clients can parse errors uniformly.
    """

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        logger.warning(
            "AppError on {} {}: {}", request.method, request.url.path, exc.message
        )
        return _error_response(
            status_code=exc.status_code,
            error_type=exc.error_type,
            message=exc.message,
            detail=exc.detail,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.info("Validation error on {} {}", request.method, request.url.path)
        return _error_response(
            status_code=422,
            error_type="validation_error",
            message="Request validation failed.",
            detail=exc.errors(),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            error_type="http_error",
            message=str(exc.detail),
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.opt(exception=exc).error(
            "Database error on {} {}", request.method, request.url.path
        )
        return _error_response(
            status_code=500,
            error_type="database_error",
            message="A database error occurred.",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.opt(exception=exc).error(
            "Unhandled error on {} {}", request.method, request.url.path
        )
        return _error_response(
            status_code=500,
            error_type="internal_error",
            message="An internal error occurred.",
        )

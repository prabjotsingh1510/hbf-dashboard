"""Logging configuration built on Loguru.

Provides a single :func:`configure_logging` entry point (called once during application startup)
that wires up:

* a console sink — colorized and verbose in development, plain in production;
* a rotating file sink — ``<log_dir>/app.log``, rotated at 10 MB with 14-day retention; and
* an interception bridge so standard-library loggers (uvicorn, SQLAlchemy) flow through Loguru
  and share the same formatting and sinks.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import FrameType

from loguru import logger

from app.core.config import Settings

_DEV_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
    "<level>{message}</level>"
)
_PROD_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}"
)

# Standard-library loggers whose records should be redirected into Loguru.
_INTERCEPTED_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "sqlalchemy.engine")


class InterceptHandler(logging.Handler):
    """A :mod:`logging` handler that forwards records to Loguru.

    This lets third-party libraries that use the standard library (uvicorn, SQLAlchemy) share the
    application's Loguru sinks and formatting instead of logging through their own handlers.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Walk back to the frame that originated the log call so file/line are accurate.
        frame: FrameType | None = logging.currentframe()
        depth = 2
        while frame is not None and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


def configure_logging(settings: Settings) -> None:
    """Configure Loguru sinks and redirect standard-library logging.

    Idempotent: it removes existing Loguru handlers before adding its own, so it is safe to call
    on every application startup.
    """
    logger.remove()

    console_format = _PROD_FORMAT if settings.is_production else _DEV_FORMAT
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format=console_format,
        colorize=not settings.is_production,
        backtrace=not settings.is_production,
        diagnose=not settings.is_production,
        enqueue=True,
    )

    log_dir = Path(settings.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_dir / "app.log",
        level=settings.log_level,
        format=_PROD_FORMAT,
        rotation="10 MB",
        retention="14 days",
        compression="zip",
        enqueue=True,
        backtrace=False,
        diagnose=False,
    )

    # Route the root standard-library logger and known noisy loggers through Loguru.
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)
    for name in _INTERCEPTED_LOGGERS:
        std_logger = logging.getLogger(name)
        std_logger.handlers = [InterceptHandler()]
        std_logger.propagate = False

    logger.debug(
        "Logging configured (level={}, environment={})",
        settings.log_level,
        settings.environment,
    )

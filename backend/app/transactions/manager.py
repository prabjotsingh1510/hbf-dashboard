"""Transaction management for the data-access layer.

``TransactionManager`` wraps a SQLAlchemy :class:`~sqlalchemy.orm.Session` and owns the unit of work
so repositories can stay commit-free. It supports context-managed transactions, automatic
SAVEPOINT-based nesting, explicit commit/rollback, and a retry hook for transient failures.

Intended usage — wrap the outermost unit of work on a fresh session::

    tm = TransactionManager(session)
    with tm.begin():
        repo.bulk_upsert(rows, spec)   # commits on exit, rolls back on error
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TypeVar

from loguru import logger
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.exceptions import TransactionException

T = TypeVar("T")


class TransactionManager:
    """Owns transaction boundaries for a single session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        """The managed session."""
        return self._session

    @contextmanager
    def begin(self) -> Iterator[Session]:
        """Run a block inside a transaction, committing on success and rolling back on error.

        If a transaction is already active, a SAVEPOINT (nested transaction) is used so inner failures
        roll back only their own work. Use this as the outermost unit of work on a fresh session.
        """
        if self._session.in_transaction():
            logger.debug("Beginning nested transaction (savepoint).")
            with self._session.begin_nested():
                yield self._session
        else:
            logger.debug("Beginning transaction.")
            with self._session.begin():
                yield self._session

    def commit(self) -> None:
        """Commit the active transaction; rolls back and raises on failure."""
        try:
            self._session.commit()
        except SQLAlchemyError as exc:
            self._session.rollback()
            raise TransactionException(f"Commit failed: {exc}") from exc

    def rollback(self) -> None:
        """Roll back the active transaction."""
        try:
            self._session.rollback()
        except SQLAlchemyError as exc:
            raise TransactionException(f"Rollback failed: {exc}") from exc

    def run_in_transaction(
        self,
        operation: Callable[[Session], T],
        *,
        retries: int = 0,
        retry_on: tuple[type[Exception], ...] = (SQLAlchemyError,),
    ) -> T:
        """Run ``operation(session)`` inside :meth:`begin`, retrying transient failures.

        This is the retry hook for transient errors (deadlocks, serialization failures). ``retries``
        is the number of *additional* attempts after the first; ``retry_on`` selects which exception
        types are retried. Non-matching exceptions propagate immediately.
        """
        attempt = 0
        while True:
            try:
                with self.begin() as session:
                    return operation(session)
            except retry_on as exc:
                attempt += 1
                if attempt > retries:
                    logger.warning("Transaction failed after {} attempt(s): {}", attempt, exc)
                    raise
                logger.info(
                    "Retrying transaction (attempt {}/{}) after: {}", attempt, retries, exc
                )

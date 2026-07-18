"""Generic, reusable repository base.

``BaseRepository`` is the single place CRUD, bulk, and query logic lives. Platform repositories
subclass it (setting ``model`` and ``external_id_column``); ad-hoc callers use
:class:`~app.repositories.generic.GenericRepository`. Connectors talk to repositories, never to
SQLAlchemy models directly.

Write methods flush but never commit — committing is the :class:`TransactionManager`'s job, so a
whole ingestion batch succeeds or fails atomically.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any, Generic, TypeVar

from sqlalchemy import (
    Result,
    func,
    literal_column,
    select,
)
from sqlalchemy import (
    insert as sa_insert,
)
from sqlalchemy import (
    inspect as sa_inspect,
)
from sqlalchemy import (
    update as sa_update,
)
from sqlalchemy.orm import DeclarativeBase, Session

from app.exceptions import RepositoryException
from app.repositories.pagination import Page, PageParams
from app.repositories.upsert import UpsertSpec, build_upsert_statement

ModelT = TypeVar("ModelT", bound=DeclarativeBase)

#: Default rows-per-statement for bulk operations (keeps statements a sane size).
DEFAULT_BATCH_SIZE = 1000


def _chunk(rows: list[dict[str, Any]], size: int) -> Iterator[list[dict[str, Any]]]:
    """Yield ``rows`` in lists of at most ``size``."""
    if size < 1:
        raise RepositoryException("batch_size must be >= 1")
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


def _as_tuple(value: Any) -> tuple[Any, ...]:
    """Normalize a single order-by expression or a sequence of them into a tuple."""
    if isinstance(value, (list, tuple)):
        return tuple(value)
    return (value,)


class BaseRepository(Generic[ModelT]):
    """Reusable data-access methods for a single mapped model."""

    #: The mapped model this repository serves. Set on a subclass or passed to ``__init__``.
    model: type[ModelT]
    #: Name of the column holding the external platform id, enabling ``get_by_external_id``.
    external_id_column: str | None = None

    def __init__(
        self,
        session: Session,
        model: type[ModelT] | None = None,
        *,
        external_id_column: str | None = None,
    ) -> None:
        self.session = session
        if model is not None:
            self.model = model
        if getattr(self, "model", None) is None:
            raise RepositoryException(
                f"{type(self).__name__} has no 'model'; set it on the subclass or pass it in."
            )
        if external_id_column is not None:
            self.external_id_column = external_id_column

    # ------------------------------------------------------------------ reads
    def get_by_id(self, entity_id: int) -> ModelT | None:
        """Return the row with this primary key, or ``None``."""
        return self.session.get(self.model, entity_id)

    def get_by_external_id(self, value: Any, *, column: str | None = None) -> ModelT | None:
        """Return the row whose external-id column equals ``value``, or ``None``."""
        col = column or self.external_id_column
        if col is None:
            raise RepositoryException(
                f"{type(self).__name__} has no external_id_column; pass column=... explicitly."
            )
        stmt = select(self.model).where(getattr(self.model, col) == value)
        return self.session.execute(stmt).scalar_one_or_none()

    def exists(self, **filters: Any) -> bool:
        """Return whether any row matches the given equality filters."""
        stmt = select(self.model).filter_by(**filters).limit(1)
        return self.session.execute(stmt).first() is not None

    def list(
        self,
        *,
        limit: int | None = None,
        offset: int | None = None,
        order_by: Any | None = None,
    ) -> Sequence[ModelT]:
        """Return rows, optionally ordered and windowed."""
        stmt = select(self.model)
        if order_by is not None:
            stmt = stmt.order_by(*_as_tuple(order_by))
        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return self.session.execute(stmt).scalars().all()

    def filter(
        self,
        *criteria: Any,
        order_by: Any | None = None,
        limit: int | None = None,
        **filters: Any,
    ) -> Sequence[ModelT]:
        """Return rows matching SQLAlchemy ``criteria`` and/or equality ``filters``."""
        stmt = select(self.model)
        if criteria:
            stmt = stmt.where(*criteria)
        if filters:
            stmt = stmt.filter_by(**filters)
        if order_by is not None:
            stmt = stmt.order_by(*_as_tuple(order_by))
        if limit is not None:
            stmt = stmt.limit(limit)
        return self.session.execute(stmt).scalars().all()

    def count(self, *criteria: Any, **filters: Any) -> int:
        """Count rows matching the given criteria/filters (all rows if none given)."""
        stmt = select(func.count()).select_from(self.model)
        if criteria:
            stmt = stmt.where(*criteria)
        if filters:
            stmt = stmt.filter_by(**filters)
        return int(self.session.execute(stmt).scalar_one())

    def paginate(self, params: PageParams, *, order_by: Any | None = None) -> Page[ModelT]:
        """Return a :class:`Page` of rows for the requested page/size."""
        total = self.count()
        stmt = select(self.model)
        if order_by is not None:
            stmt = stmt.order_by(*_as_tuple(order_by))
        stmt = stmt.offset(params.offset).limit(params.limit)
        items = self.session.execute(stmt).scalars().all()
        return Page(items=items, total=total, page=params.page, page_size=params.page_size)

    # ----------------------------------------------------------------- writes
    def create(self, data: Mapping[str, Any] | ModelT) -> ModelT:
        """Insert one row from a dict of values or a model instance; returns the persisted instance."""
        instance = self.model(**data) if isinstance(data, Mapping) else data
        self.session.add(instance)
        self.session.flush()
        return instance

    def update(self, instance: ModelT, values: Mapping[str, Any]) -> ModelT:
        """Apply ``values`` to a managed instance and flush."""
        for key, value in values.items():
            setattr(instance, key, value)
        self.session.flush()
        return instance

    def delete(self, instance: ModelT) -> None:
        """Delete a managed instance and flush."""
        self.session.delete(instance)
        self.session.flush()

    def bulk_insert(
        self, rows: Sequence[Mapping[str, Any]], *, batch_size: int = DEFAULT_BATCH_SIZE
    ) -> int:
        """INSERT many rows via executemany; returns the number of rows sent."""
        materialized = [dict(r) for r in rows]
        if not materialized:
            return 0
        for batch in _chunk(materialized, batch_size):
            self.session.execute(sa_insert(self.model), batch)
        return len(materialized)

    def bulk_update(
        self, rows: Sequence[Mapping[str, Any]], *, batch_size: int = DEFAULT_BATCH_SIZE
    ) -> int:
        """UPDATE many rows by primary key; each row must include the PK. Returns rows sent."""
        materialized = [dict(r) for r in rows]
        if not materialized:
            return 0
        pk = self._primary_key_name()
        missing = [i for i, r in enumerate(materialized) if pk not in r]
        if missing:
            raise RepositoryException(
                f"bulk_update rows at {missing} are missing primary key {pk!r}."
            )
        for batch in _chunk(materialized, batch_size):
            self.session.execute(sa_update(self.model), batch)
        return len(materialized)

    def bulk_upsert(
        self,
        rows: Sequence[Mapping[str, Any]],
        spec: UpsertSpec,
        *,
        batch_size: int = DEFAULT_BATCH_SIZE,
    ) -> int:
        """INSERT ... ON CONFLICT many rows; returns the total affected row count.

        The count comes from ``RETURNING``, not ``cursor.rowcount``. SQLAlchemy only populates
        ``rowcount`` for UPDATE/DELETE — for an INSERT that returns no rows it releases the cursor and
        ``rowcount`` is ``-1``, so this silently returned ``-1`` per batch until it was fixed.

        PostgreSQL returns one row per row actually written, which is both correct and more
        informative than a rowcount: under ``DO NOTHING`` a skipped conflict writes nothing and so is
        not counted. ``RETURNING 1`` is used rather than the primary key, because this method must keep
        working for any mapped model — including one with a composite key and no single id column.
        """
        materialized = [dict(r) for r in rows]
        if not materialized:
            return 0
        affected = 0
        for batch in _chunk(materialized, batch_size):
            statement = build_upsert_statement(self.model, batch, spec)
            result: Result[Any] = self.session.execute(statement.returning(literal_column("1")))
            affected += len(result.fetchall())
        return affected

    # ----------------------------------------------------------------- helpers
    def _primary_key_name(self) -> str:
        """Return the single primary-key column name for this model."""
        pk_columns = sa_inspect(self.model).primary_key
        if len(pk_columns) != 1:
            raise RepositoryException(
                f"{self.model.__name__} does not have a single-column primary key."
            )
        return str(pk_columns[0].name)

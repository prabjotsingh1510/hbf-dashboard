"""SQLAlchemy Session factory construction.

Kept separate from the engine so the two concerns can be tested and reasoned about independently.
The resulting factory is owned by :class:`~app.db.database.Database`; request-scoped sessions are
handed out via the ``get_db`` dependency in ``app/api/deps.py``.
"""

from __future__ import annotations

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a configured :class:`sessionmaker` bound to ``engine``.

    * ``autoflush=False`` — flushes are explicit, avoiding surprise SQL mid-transaction.
    * ``autocommit=False`` — transactions are explicit (SQLAlchemy 2.x has no other mode).
    * ``expire_on_commit=False`` — ORM instances stay usable after commit, which is convenient
      when returning objects from request handlers.
    """
    return sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

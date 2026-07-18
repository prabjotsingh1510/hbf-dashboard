"""The bulk_upsert row-count fix is a framework fix, not a Shopify one.

``bulk_upsert`` lives on ``BaseRepository`` and is called through ``GenericRepository``, so every
connector shares one implementation. These tests prove that concretely against the **Meta** and
**Google** raw tables — platforms with no connector code written yet — using nothing but the generic
repository. When those connectors are built they inherit truthful counts with no work of their own.

If someone ever reintroduces the ``cursor.rowcount`` bug, these fail with ``-1`` alongside the Shopify
and Widget tests, making it obvious the defect is framework-wide.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.db.models.raw.google_campaign import RawGoogleCampaign
from app.db.models.raw.meta_campaign import RawMetaCampaign
from app.repositories.generic import GenericRepository
from app.repositories.upsert import ConflictAction, UpsertSpec

pytestmark = pytest.mark.usefixtures("pg_engine")


@pytest.fixture()
def session(pg_engine: Engine) -> Iterator[Session]:
    with Session(pg_engine) as db_session:
        yield db_session
        db_session.rollback()
    with pg_engine.begin() as connection:
        connection.execute(
            text("TRUNCATE raw.raw_meta_campaigns, raw.raw_google_campaigns RESTART IDENTITY CASCADE")
        )


def test_meta_campaigns_get_truthful_counts_with_no_connector_code(session: Session) -> None:
    repo = GenericRepository(session, RawMetaCampaign)
    spec = UpsertSpec(conflict_columns=("meta_campaign_id",))

    assert repo.bulk_upsert([{"meta_campaign_id": "m-1", "name": "Prospecting"}], spec) == 1
    # 1 conflict (update) + 1 new (insert).
    assert (
        repo.bulk_upsert(
            [{"meta_campaign_id": "m-1", "name": "Prospecting v2"}, {"meta_campaign_id": "m-2", "name": "Retargeting"}],
            spec,
        )
        == 2
    )
    session.flush()
    session.expire_all()
    assert repo.count() == 2


def test_google_campaigns_get_truthful_counts_with_no_connector_code(session: Session) -> None:
    repo = GenericRepository(session, RawGoogleCampaign)
    spec = UpsertSpec(conflict_columns=("google_campaign_id",))

    assert repo.bulk_upsert([{"google_campaign_id": "g-1", "name": "Search Brand"}], spec) == 1
    assert (
        repo.bulk_upsert(
            [{"google_campaign_id": "g-1", "name": "Search Brand v2"}, {"google_campaign_id": "g-2", "name": "PMax"}],
            spec,
        )
        == 2
    )
    session.flush()
    session.expire_all()
    assert repo.count() == 2


def test_do_nothing_is_exact_for_any_platform(session: Session) -> None:
    """The DO NOTHING refinement is inherited too — a skipped conflict is not counted as a write."""
    repo = GenericRepository(session, RawMetaCampaign)
    spec = UpsertSpec(conflict_columns=("meta_campaign_id",), action=ConflictAction.DO_NOTHING)

    assert repo.bulk_upsert([{"meta_campaign_id": "d-1", "name": "First"}], spec) == 1
    assert repo.bulk_upsert([{"meta_campaign_id": "d-1", "name": "Ignored"}], spec) == 0
    session.flush()
    session.expire_all()
    assert repo.get_by_external_id("d-1", column="meta_campaign_id").name == "First"  # type: ignore[union-attr]

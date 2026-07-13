"""ORM model packages grouped by data layer: ``raw``, ``reference``, ``analytics``, ``system``.

Importing this package imports every layer package, which registers all models on
``Base.metadata``. Alembic's ``env.py`` imports this module so autogenerate sees the full schema.

The star re-exports give a single import site (``from app.db.models import FactOrder``) while each
model still lives in its own single-responsibility module.
"""

from app.db.models import analytics, raw, reference, system
from app.db.models.analytics import *  # noqa: F401,F403
from app.db.models.raw import *  # noqa: F401,F403
from app.db.models.reference import *  # noqa: F401,F403
from app.db.models.system import *  # noqa: F401,F403

__all__ = [
    "analytics",
    "raw",
    "reference",
    "system",
]

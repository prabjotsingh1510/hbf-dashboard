"""A directly-instantiable repository for any model.

Use :class:`GenericRepository` for ad-hoc access to a model that doesn't (yet) have its own typed
repository::

    repo = GenericRepository(session, RawShopifyOrder, external_id_column="shopify_order_id")

For a model with domain-specific query methods, subclass
:class:`~app.repositories.base.BaseRepository` instead.
"""

from __future__ import annotations

from app.repositories.base import BaseRepository, ModelT


class GenericRepository(BaseRepository[ModelT]):
    """A concrete, model-agnostic repository. Behaviour is entirely inherited from BaseRepository."""

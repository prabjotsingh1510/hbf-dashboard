"""Reference / dimension models (schema: ``ref``).

Importing this package registers every reference model on ``Base.metadata``.

Shared dimensions (marketplace, currency, country, brand, product_category) plus mapping tables:
``marketplace_mapping`` (one internal product -> its per-marketplace product ids) and
``campaign_mapping`` (many platform campaigns -> one internal business campaign).
"""

from app.db.models.reference.brand import Brand
from app.db.models.reference.campaign_mapping import CampaignMapping
from app.db.models.reference.country import Country
from app.db.models.reference.currency import Currency
from app.db.models.reference.marketplace import Marketplace
from app.db.models.reference.marketplace_mapping import MarketplaceMapping
from app.db.models.reference.product_category import ProductCategory

__all__ = [
    "Brand",
    "CampaignMapping",
    "Country",
    "Currency",
    "Marketplace",
    "MarketplaceMapping",
    "ProductCategory",
]

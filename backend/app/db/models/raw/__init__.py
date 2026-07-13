"""Raw-layer models (schema: ``raw``).

Importing this package registers every raw model on ``Base.metadata``.

Raw tables are IMMUTABLE by policy: ingestion connectors only INSERT or UPSERT by source id and
never UPDATE or DELETE historical rows. This preserves an exact, replayable copy of each source
payload so analytics can always be recomputed from untouched raw data.
"""

from app.db.models.raw.amazon import RawAmazon
from app.db.models.raw.blinkit import RawBlinkit
from app.db.models.raw.firstcry import RawFirstcry
from app.db.models.raw.google_campaign import RawGoogleCampaign
from app.db.models.raw.google_insight_daily import RawGoogleInsightDaily
from app.db.models.raw.manual_bik import RawManualBik
from app.db.models.raw.manual_shopflo import RawManualShopflo
from app.db.models.raw.meta_campaign import RawMetaCampaign
from app.db.models.raw.meta_insight_daily import RawMetaInsightDaily
from app.db.models.raw.shopify_collection import RawShopifyCollection
from app.db.models.raw.shopify_customer import RawShopifyCustomer
from app.db.models.raw.shopify_inventory import RawShopifyInventoryLevel
from app.db.models.raw.shopify_line_item import RawShopifyLineItem
from app.db.models.raw.shopify_order import RawShopifyOrder
from app.db.models.raw.shopify_product import RawShopifyProduct
from app.db.models.raw.shopify_refund import RawShopifyRefund
from app.db.models.raw.shopify_transaction import RawShopifyTransaction

__all__ = [
    "RawAmazon",
    "RawBlinkit",
    "RawFirstcry",
    "RawGoogleCampaign",
    "RawGoogleInsightDaily",
    "RawManualBik",
    "RawManualShopflo",
    "RawMetaCampaign",
    "RawMetaInsightDaily",
    "RawShopifyCollection",
    "RawShopifyCustomer",
    "RawShopifyInventoryLevel",
    "RawShopifyLineItem",
    "RawShopifyOrder",
    "RawShopifyProduct",
    "RawShopifyRefund",
    "RawShopifyTransaction",
]

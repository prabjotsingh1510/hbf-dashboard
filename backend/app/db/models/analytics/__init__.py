"""Analytics-layer models (schema: ``analytics``).

Importing this package registers every analytics model on ``Base.metadata``.

Cleaned, normalized business facts: ``fact_orders``, ``fact_products``, ``fact_customers``,
``fact_marketing``. KPIs are NEVER materialized here — they are always computed on demand from these
fact tables by the business-logic layer.
"""

from app.db.models.analytics.fact_customers import FactCustomer
from app.db.models.analytics.fact_marketing import FactMarketing
from app.db.models.analytics.fact_orders import FactOrder
from app.db.models.analytics.fact_products import FactProduct

__all__ = [
    "FactCustomer",
    "FactMarketing",
    "FactOrder",
    "FactProduct",
]

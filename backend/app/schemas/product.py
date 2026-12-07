from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import MarginBand, RelationType


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    category: str
    price: Decimal
    inventory: int
    margin_band: MarginBand
    is_active: bool
    created_at: datetime


class ProductPerformanceOut(BaseModel):
    """
    Real, currently-computable performance signals only — no trend
    classification (that requires the detection engine in a later
    phase). All figures are derived directly from order_items/orders.
    """
    product_id: UUID
    total_quantity_sold: int
    total_revenue: Decimal
    order_count: int
    orders_last_30_days: int
    orders_prior_30_days: int


class RelatedProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product: ProductOut
    relation_type: RelationType
    strength_score: Decimal

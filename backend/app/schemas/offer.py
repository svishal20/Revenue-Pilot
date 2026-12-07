from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import DiscountType


class OfferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    campaign_id: UUID | None
    code: str
    discount_type: DiscountType
    discount_value: Decimal
    max_uses: int | None
    times_used: int
    expires_at: datetime | None
    created_at: datetime

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import CustomerSegment


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    phone: str | None
    segment: CustomerSegment
    lifetime_value: Decimal
    first_order_at: datetime | None
    last_order_at: datetime | None
    created_at: datetime


class CustomerDetailOut(CustomerOut):
    """
    Same fields as CustomerOut today. Kept as a separate schema because
    detail views commonly grow additional fields (e.g. computed risk
    signals) that the list view shouldn't carry — so list vs detail can
    diverge later without a breaking change to the list schema.
    """
    pass

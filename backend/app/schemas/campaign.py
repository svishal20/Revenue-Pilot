from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import CampaignStatus, CampaignTargetStatus, CampaignType


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    opportunity_id: UUID | None
    name: str
    type: CampaignType
    budget: Decimal
    discount_percent: Decimal | None
    status: CampaignStatus
    created_at: datetime


class CampaignTargetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    customer_id: UUID
    status: CampaignTargetStatus
    converted_order_id: UUID | None
    created_at: datetime

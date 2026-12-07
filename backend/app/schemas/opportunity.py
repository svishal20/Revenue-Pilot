from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import ActionStatus, OpportunityPriority, OpportunityType, RiskLevel


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: OpportunityType
    title: str
    affected_customer_ids: list
    affected_product_ids: list
    estimated_revenue: Decimal
    estimated_cost: Decimal
    estimated_roi: Decimal | None
    confidence: Decimal
    reasoning: str
    recommended_action: dict
    risk_level: RiskLevel
    status: ActionStatus
    priority: OpportunityPriority
    priority_score: Decimal
    supporting_metrics: dict
    evidence: dict
    created_at: datetime


class OpportunitySummaryOut(BaseModel):
    total_opportunities: int
    by_priority: dict[str, int]
    by_type: dict[str, int]
    by_status: dict[str, int]
    total_estimated_revenue_impact: Decimal
    top_opportunities: list[OpportunityOut]

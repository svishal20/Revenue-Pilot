from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import ActionStatus, OpportunityPriority, OpportunityType
from app.modules.opportunities import service
from app.modules.opportunities.detection import run_detection
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params
from app.schemas.opportunity import OpportunityOut, OpportunitySummaryOut

router = APIRouter(prefix="/api/opportunities", tags=["opportunities"])

SORT_OPTIONS = ("priority", "impact", "confidence")


def ensure_opportunities_detected(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
) -> CurrentMerchant:
    """
    Runs the Phase 5 detection engine for the current merchant before
    any read below executes, so the opportunities table always reflects
    current data. There is no background scheduler yet -- this is the
    simplest correct way to keep opportunities fresh without one. The
    engine is idempotent (upserts by (merchant_id, type) among open-
    status rows), so calling it on every GET is safe and cheap at this
    dataset scale (all underlying queries are indexed aggregates, see
    Phase 4's EXPLAIN ANALYZE verification).
    """
    run_detection(db, merchant.id)
    return merchant


@router.get("", response_model=Page[OpportunityOut])
def list_opportunities(
    type: OpportunityType | None = Query(None),
    status: ActionStatus | None = Query(None),
    priority: OpportunityPriority | None = Query(None),
    sort_by: str = Query("priority", pattern="^(priority|impact|confidence)$"),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(ensure_opportunities_detected),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_opportunities(
        db, merchant.id, pagination, type=type, status=status, priority=priority, sort_by=sort_by,
    )
    return Page[OpportunityOut](
        items=[OpportunityOut.model_validate(o) for o in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/summary", response_model=OpportunitySummaryOut)
def get_opportunity_summary(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(ensure_opportunities_detected),
):
    data = service.get_opportunity_summary(db, merchant.id)
    return OpportunitySummaryOut(
        total_opportunities=data["total_opportunities"],
        by_priority=data["by_priority"],
        by_type=data["by_type"],
        by_status=data["by_status"],
        total_estimated_revenue_impact=data["total_estimated_revenue_impact"],
        top_opportunities=[OpportunityOut.model_validate(o) for o in data["top_opportunities"]],
    )


@router.get("/{opportunity_id}", response_model=OpportunityOut)
def get_opportunity(
    opportunity_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(ensure_opportunities_detected),
):
    opportunity = service.get_opportunity(db, merchant.id, opportunity_id)
    if opportunity is None:
        raise NotFoundError("Opportunity not found")
    return OpportunityOut.model_validate(opportunity)

"""Opportunity data access, scoped by merchant_id.

As of Phase 5, opportunities are kept fresh by the detection engine
(app/modules/opportunities/detection.py), invoked by the router before
these read functions run. This module only reads/aggregates.
"""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import ActionStatus, OpportunityPriority, OpportunityType
from app.models.opportunity import Opportunity
from app.schemas.common import PaginationParams

SORT_COLUMNS = {
    "priority": Opportunity.priority_score,
    "impact": Opportunity.estimated_revenue,
    "confidence": Opportunity.confidence,
}
DEFAULT_SORT = "priority"


def list_opportunities(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    type: OpportunityType | None = None,
    status: ActionStatus | None = None,
    priority: OpportunityPriority | None = None,
    sort_by: str = DEFAULT_SORT,
) -> tuple[list[Opportunity], int]:
    conditions = [Opportunity.merchant_id == merchant_id]
    if type:
        conditions.append(Opportunity.type == type)
    if status:
        conditions.append(Opportunity.status == status)
    if priority:
        conditions.append(Opportunity.priority == priority)

    total = db.execute(select(func.count()).select_from(Opportunity).where(*conditions)).scalar_one()

    sort_column = SORT_COLUMNS.get(sort_by, Opportunity.priority_score)
    stmt = (
        select(Opportunity)
        .where(*conditions)
        .order_by(sort_column.desc(), Opportunity.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_opportunity(db: Session, merchant_id: UUID, opportunity_id: UUID) -> Opportunity | None:
    stmt = select(Opportunity).where(Opportunity.merchant_id == merchant_id, Opportunity.id == opportunity_id)
    return db.execute(stmt).scalar_one_or_none()


def get_opportunity_summary(db: Session, merchant_id: UUID) -> dict:
    total = db.execute(
        select(func.count()).select_from(Opportunity).where(Opportunity.merchant_id == merchant_id)
    ).scalar_one()

    by_priority_rows = db.execute(
        select(Opportunity.priority, func.count())
        .where(Opportunity.merchant_id == merchant_id)
        .group_by(Opportunity.priority)
    ).all()
    by_priority = {p.value: c for p, c in by_priority_rows}

    by_type_rows = db.execute(
        select(Opportunity.type, func.count())
        .where(Opportunity.merchant_id == merchant_id)
        .group_by(Opportunity.type)
    ).all()
    by_type = {t.value: c for t, c in by_type_rows}

    by_status_rows = db.execute(
        select(Opportunity.status, func.count())
        .where(Opportunity.merchant_id == merchant_id)
        .group_by(Opportunity.status)
    ).all()
    by_status = {s.value: c for s, c in by_status_rows}

    total_impact = db.execute(
        select(func.coalesce(func.sum(Opportunity.estimated_revenue), 0))
        .where(Opportunity.merchant_id == merchant_id)
    ).scalar_one()

    top = db.execute(
        select(Opportunity)
        .where(Opportunity.merchant_id == merchant_id)
        .order_by(Opportunity.priority_score.desc())
        .limit(5)
    ).scalars().all()

    return {
        "total_opportunities": total,
        "by_priority": by_priority,
        "by_type": by_type,
        "by_status": by_status,
        "total_estimated_revenue_impact": Decimal(total_impact),
        "top_opportunities": list(top),
    }

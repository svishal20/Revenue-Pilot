from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import PaymentStatus
from app.modules.payments import recovery, service
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params
from app.schemas.payment import PaymentOut, RecoveryOpportunityOut

router = APIRouter(prefix="/api/payments", tags=["payments"])


@router.get("/recovery-opportunities", response_model=list[RecoveryOpportunityOut])
def list_recovery_opportunities(
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    """
    Ranked FAILED-payment recovery candidates -- the exact same
    deterministic formula the Phase 12 AI agent uses
    (app/modules/payments/recovery.py), available over plain REST so
    the Dashboard/Payments pages work identically whether or not
    AI_API_KEY is configured.
    """
    candidates = recovery.get_recovery_candidates(db, merchant.id, limit)
    return [RecoveryOpportunityOut(**c.__dict__) for c in candidates]


@router.get("", response_model=Page[PaymentOut])
def list_payments(
    status: PaymentStatus | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_payments(db, merchant.id, pagination, status=status)
    return Page[PaymentOut](
        items=[PaymentOut.model_validate(p) for p in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/{payment_id}", response_model=PaymentOut)
def get_payment(
    payment_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    payment = service.get_payment(db, merchant.id, payment_id)
    if payment is None:
        raise NotFoundError("Payment not found")
    return PaymentOut.model_validate(payment)

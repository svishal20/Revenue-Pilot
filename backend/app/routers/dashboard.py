from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.db.session import get_db
from app.modules.dashboard import recovery, service
from app.schemas.dashboard import DashboardSummaryOut, RevenueRecoveryMetricsOut

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardSummaryOut)
def get_dashboard(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    """Merchant-scoped summary metrics computed directly from real transactional data."""
    return service.get_dashboard_summary(db, merchant.id)


@router.get("/recovery", response_model=RevenueRecoveryMetricsOut)
def get_dashboard_recovery(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    """
    Phase 14 AI Revenue Recovery metrics -- potential/recovered revenue,
    recovery rate, and recovery action outcome counts, computed live
    from real Payment/Action rows (see
    app/modules/dashboard/recovery.py for the exact formulas).
    `recovered_revenue` only ever counts a payment with a real EXECUTED
    payment_recovery Action AND a currently authorized/captured status
    -- never a preview, an AI estimate, or a SIMULATE-mode action.
    """
    return recovery.get_recovery_metrics(db, merchant.id)

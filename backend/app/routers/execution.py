from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import ActionExecutionStatus, PolicyActionType
from app.modules.execution import service
from app.modules.razorpay.adapter import RazorpayAdapter, build_razorpay_adapter
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params
from app.schemas.execution import ActionOut, ExecutionExecuteRequest, ExecutionPreviewRequest

router = APIRouter(prefix="/api/execution", tags=["execution"])


@router.post("/preview", response_model=ActionOut)
def preview_execution(
    payload: ExecutionPreviewRequest,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    """
    Evaluates a proposed growth action against this merchant's REAL,
    current policy (app/modules/policies/engine.py) and persists the
    result as an Action row -- ALLOW becomes PREVIEWED (executable),
    DENY becomes DENIED (never executable), REQUIRES_REVIEW becomes
    REQUIRES_REVIEW (executable only after approval). Nothing is
    actually executed by this endpoint.
    """
    action = service.preview_action(db, merchant.id, payload)
    return ActionOut.model_validate(action)


@router.post("/execute", response_model=ActionOut)
def execute_execution(
    payload: ExecutionExecuteRequest,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    razorpay_adapter: RazorpayAdapter = Depends(build_razorpay_adapter),
):
    """
    Executes a previously-previewed action by id. The policy is always
    re-evaluated against the CURRENT policy and CURRENT action history
    immediately before execution. A DENY on that recheck raises 400; a
    REQUIRES_REVIEW without `approved_by` raises 400; an action already
    in a terminal non-executed state (DENIED/CANCELLED) raises 409. An
    already-EXECUTED action is returned unchanged (idempotent -- safe
    to retry / send duplicate requests for). A real execution-time
    failure (e.g. the linked product's inventory hit zero after
    preview, or -- for a LIVE payment_recovery action -- a Razorpay
    error) is NOT an HTTP error -- it is recorded on the Action row as
    status=FAILED with `failure_reason` set, and returned as 200.
    """
    action = service.execute_action(db, merchant.id, payload, razorpay_adapter)
    return ActionOut.model_validate(action)


@router.get("/actions", response_model=Page[ActionOut])
def list_execution_actions(
    status: ActionExecutionStatus | None = Query(None),
    action_type: PolicyActionType | None = Query(None),
    customer_id: UUID | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_actions(
        db, merchant.id, pagination, status=status, action_type=action_type, customer_id=customer_id
    )
    return Page[ActionOut](
        items=[ActionOut.model_validate(a) for a in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/actions/{action_id}", response_model=ActionOut)
def get_execution_action(
    action_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    action = service.get_action(db, merchant.id, action_id)
    if action is None:
        raise NotFoundError("Action not found")
    return ActionOut.model_validate(action)

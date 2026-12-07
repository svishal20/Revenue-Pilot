from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.modules.audit import service
from app.schemas.audit import AuditLogOut
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params

router = APIRouter(prefix="/api/audit-logs", tags=["audit"])

# NOTE: this router intentionally defines GET routes only. There is no
# POST/PUT/PATCH/DELETE here -- audit history cannot be modified through
# this API because no such route exists, not merely because of a
# convention or a permission check that could be misconfigured.


@router.get("", response_model=Page[AuditLogOut])
def list_audit_logs(
    event_type: str | None = Query(None),
    entity_type: str | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_audit_logs(db, merchant.id, pagination, event_type=event_type, entity_type=entity_type)
    return Page[AuditLogOut](
        items=[AuditLogOut.model_validate(a) for a in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/{log_id}", response_model=AuditLogOut)
def get_audit_log(
    log_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    log = service.get_audit_log(db, merchant.id, log_id)
    if log is None:
        raise NotFoundError("Audit log entry not found")
    return AuditLogOut.model_validate(log)

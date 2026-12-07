"""
Audit log data access. Reads are strictly used by the read-only API
layer (see app/routers/audit.py, which exposes no mutating route for
this resource at all -- audit history cannot be altered through the
HTTP API by construction, not merely by convention).

`record_audit_log` below is the one write path, called only from
server-side domain logic that needs to leave an append-only trail of
something that actually happened (e.g. the Phase 8 execution engine
after a policy decision or an actual execution) -- never reachable
directly from a client request body.
"""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.enums import ActorType
from app.schemas.common import PaginationParams


def list_audit_logs(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    event_type: str | None = None,
    entity_type: str | None = None,
) -> tuple[list[AuditLog], int]:
    conditions = [AuditLog.merchant_id == merchant_id]
    if event_type:
        conditions.append(AuditLog.event_type == event_type)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)

    total = db.execute(select(func.count()).select_from(AuditLog).where(*conditions)).scalar_one()
    stmt = (
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_audit_log(db: Session, merchant_id: UUID, log_id: UUID) -> AuditLog | None:
    stmt = select(AuditLog).where(AuditLog.merchant_id == merchant_id, AuditLog.id == log_id)
    return db.execute(stmt).scalar_one_or_none()


def record_audit_log(
    db: Session,
    merchant_id: UUID,
    *,
    actor_type: ActorType,
    event_type: str,
    entity_type: str,
    entity_id: str | None = None,
    actor_id: str | None = None,
    request_id: str | None = None,
    metadata: dict | None = None,
) -> AuditLog:
    """Never include secrets (API keys, payment credentials, full card/bank details) in `metadata`."""
    log = AuditLog(
        merchant_id=merchant_id,
        actor_type=actor_type,
        actor_id=actor_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        metadata_json=metadata or {},
    )
    db.add(log)
    db.flush()
    return log

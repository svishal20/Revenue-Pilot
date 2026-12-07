import uuid

from sqlalchemy import Enum, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ActorType
from app.models.mixins import TimestampMixin, UUIDPKMixin


class AuditLog(Base, UUIDPKMixin, TimestampMixin):
    """
    Append-only audit trail. `metadata_json` must never contain secrets
    (API keys, payment credentials, full card/bank details) — this is
    enforced by convention in the audit-writing service
    (`app/modules/audit/service.py::record_audit_log`, used by the
    Phase 8 execution engine), not by this model alone.
    """
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_merchant_created", "merchant_id", "created_at"),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_type: Mapped[ActorType] = mapped_column(Enum(ActorType, name="actor_type"), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Named metadata_json at the Python/DB-column level to avoid clashing
    # with SQLAlchemy's reserved `Base.metadata` attribute; the actual
    # column name in Postgres remains "metadata".
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)

    merchant = relationship("Merchant")

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPKMixin


class PaymentEvent(Base, UUIDPKMixin, TimestampMixin):
    """
    Phase 11: an append-only record of every Razorpay webhook event
    received, independent of whether RevenuePilot has a matching
    internal Payment row for it.

    This IS the idempotency ledger for webhook processing -- the unique
    constraint on (provider, provider_event_id) is what makes a
    duplicate delivery of the same event a safe no-op. Razorpay (like
    most payment providers) explicitly documents that the same webhook
    can be delivered more than once (e.g. retried after a slow
    response), so this table -- not application-level state -- is the
    actual guarantee against double-processing.

    `merchant_id` is nullable because a webhook event's merchant cannot
    always be resolved (e.g. a payment id RevenuePilot has never seen).
    The event is still recorded for audit purposes even when merchant
    scoping fails, but it is never surfaced through any merchant-scoped
    read endpoint in that case (see app/modules/webhooks/service.py).
    """

    __tablename__ = "payment_events"
    __table_args__ = (
        UniqueConstraint("provider", "provider_event_id", name="uq_payment_events_provider_event_id"),
    )

    merchant_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="razorpay")
    provider_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    provider_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Curated, non-sensitive normalized fields only (e.g. the
    # RevenuePilot reference_id we embedded when creating a Payment
    # Link) -- never the full raw webhook body, which can carry
    # arbitrary merchant/customer-entered notes text.
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    merchant = relationship("Merchant")
    payment = relationship("Payment")

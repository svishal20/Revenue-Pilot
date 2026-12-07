import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import PaymentStatus
from app.models.mixins import TimestampMixin, UUIDPKMixin


class Payment(Base, UUIDPKMixin, TimestampMixin):
    """
    A payment attempt against an order.

    `idempotency_key` is unique at the database level (not just checked
    in application code) so a retried execution can never create a
    second real charge for the same logical action — this is the
    concrete mechanism behind the "no duplicate payment" requirement.
    """
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_payments_amount_nonneg"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    razorpay_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    razorpay_payment_link_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status"), nullable=False, default=PaymentStatus.CREATED
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    # Reference only (e.g. a Razorpay webhook event id) — never the raw
    # webhook payload or any credential, per the audit-safety requirement.
    raw_webhook_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)

    order = relationship("Order")
    merchant = relationship("Merchant")

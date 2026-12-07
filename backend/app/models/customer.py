import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import CustomerSegment
from app.models.mixins import TimestampMixin, UUIDPKMixin


class Customer(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("merchant_id", "email", name="uq_customers_merchant_email"),
        Index("ix_customers_merchant_segment", "merchant_id", "segment"),
        Index("ix_customers_merchant_last_order", "merchant_id", "last_order_at"),
        CheckConstraint("lifetime_value >= 0", name="ck_customers_lifetime_value_nonneg"),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    first_order_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_order_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    lifetime_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    segment: Mapped[CustomerSegment] = mapped_column(
        Enum(CustomerSegment, name="customer_segment"), nullable=False, default=CustomerSegment.NEW, index=True
    )

    merchant = relationship("Merchant")
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")

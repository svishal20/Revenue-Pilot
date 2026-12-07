import uuid
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Enum, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import MarginBand, RelationType
from app.models.mixins import TimestampMixin, UUIDPKMixin


class Product(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "products"
    __table_args__ = (
        Index("ix_products_merchant_category", "merchant_id", "category"),
        CheckConstraint("price >= 0", name="ck_products_price_nonneg"),
        CheckConstraint("inventory >= 0", name="ck_products_inventory_nonneg"),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    inventory: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    margin_band: Mapped[MarginBand] = mapped_column(
        Enum(MarginBand, name="margin_band"), nullable=False, default=MarginBand.MEDIUM
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    merchant = relationship("Merchant")


class ProductRelation(Base, UUIDPKMixin, TimestampMixin):
    """
    Directed product-to-product relationship (cross-sell/upsell/bundle),
    used by the opportunity-detection engine in a later phase.
    """
    __tablename__ = "product_relations"
    __table_args__ = (
        UniqueConstraint(
            "product_id", "related_product_id", "relation_type", name="uq_product_relations_unique_edge"
        ),
        CheckConstraint("product_id != related_product_id", name="ck_product_relations_no_self_reference"),
        CheckConstraint(
            "strength_score >= 0 AND strength_score <= 1", name="ck_product_relations_strength_range"
        ),
        Index("ix_product_relations_product_id", "product_id"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    related_product_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    relation_type: Mapped[RelationType] = mapped_column(Enum(RelationType, name="relation_type"), nullable=False)
    strength_score: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)

    product = relationship("Product", foreign_keys=[product_id])
    related_product = relationship("Product", foreign_keys=[related_product_id])

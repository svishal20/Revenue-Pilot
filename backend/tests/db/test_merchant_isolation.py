"""
Verifies that merchant-scoped queries never leak another merchant's
data -- the multi-tenant isolation requirement from Phase 2 Section 3.
Skipped (not silently passed) if Postgres is unreachable.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import insert, select
from sqlalchemy.orm import sessionmaker

from app.models.customer import Customer
from app.models.merchant import Merchant
from app.models.product import Product

pytestmark = pytest.mark.db

SEEDED_MERCHANT_ID = "11111111-1111-1111-1111-111111111111"


def test_merchant_scoped_queries_do_not_leak_other_merchants(seeded_test_db):
    engine = seeded_test_db
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = Session()
    now = datetime.now(timezone.utc)
    other_merchant_id = uuid.uuid4()
    other_customer_id = uuid.uuid4()
    other_product_id = uuid.uuid4()

    try:
        # Insert a second, unrelated merchant with its own customer/product.
        session.execute(insert(Merchant.__table__), [{
            "id": other_merchant_id, "business_name": "Isolation Test Co",
            "industry": "Test", "created_at": now, "updated_at": now,
        }])
        session.execute(insert(Customer.__table__), [{
            "id": other_customer_id, "merchant_id": other_merchant_id,
            "name": "Isolated Customer", "email": "isolated@example.com",
            "phone": None, "first_order_at": None, "last_order_at": None,
            "lifetime_value": Decimal("0.00"), "segment": "NEW",
            "created_at": now, "updated_at": now,
        }])
        session.execute(insert(Product.__table__), [{
            "id": other_product_id, "merchant_id": other_merchant_id,
            "name": "Isolated Product", "category": "Test",
            "price": Decimal("100.00"), "inventory": 10,
            "margin_band": "MEDIUM", "is_active": True,
            "created_at": now, "updated_at": now,
        }])
        session.commit()

        # A query scoped to the seeded demo merchant must never return
        # the other merchant's rows.
        seeded_customer_ids = {
            str(row[0]) for row in session.execute(
                select(Customer.id).where(Customer.merchant_id == SEEDED_MERCHANT_ID)
            ).all()
        }
        assert str(other_customer_id) not in seeded_customer_ids

        seeded_product_ids = {
            str(row[0]) for row in session.execute(
                select(Product.id).where(Product.merchant_id == SEEDED_MERCHANT_ID)
            ).all()
        }
        assert str(other_product_id) not in seeded_product_ids

        # And a query scoped to the OTHER merchant must never see the
        # seeded demo merchant's thousands of customers/products.
        other_scoped_customers = session.execute(
            select(Customer.id).where(Customer.merchant_id == other_merchant_id)
        ).all()
        assert len(other_scoped_customers) == 1

    finally:
        # Clean up the temporary merchant (cascades to its customer/product).
        session.execute(Merchant.__table__.delete().where(Merchant.__table__.c.id == other_merchant_id))
        session.commit()
        session.close()

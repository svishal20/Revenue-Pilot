"""
Verifies the seed script against a REAL PostgreSQL database
(TEST_DATABASE_URL). Skipped (not silently passed) if Postgres is
unreachable -- see conftest.postgres_available.
"""
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

pytestmark = pytest.mark.db

MERCHANT_ID = "11111111-1111-1111-1111-111111111111"
BACKEND_DIR = Path(__file__).resolve().parents[2]


def test_seed_completes_and_hits_target_record_counts(seeded_test_db):
    engine = seeded_test_db
    with engine.connect() as conn:
        counts = {
            table: conn.execute(
                text(f"SELECT count(*) FROM {table} WHERE merchant_id = :mid"), {"mid": MERCHANT_ID}
            ).scalar()
            for table in ["customers", "products", "orders", "campaigns", "offers", "policies"]
        }
        order_items_count = conn.execute(text("""
            SELECT count(*) FROM order_items oi
            JOIN orders o ON oi.order_id = o.id
            WHERE o.merchant_id = :mid
        """), {"mid": MERCHANT_ID}).scalar()

    assert counts["customers"] >= 5000, f"Expected 5000+ customers, got {counts['customers']}"
    assert counts["products"] >= 500, f"Expected 500+ products, got {counts['products']}"
    assert counts["orders"] >= 10000, f"Expected 10000+ orders, got {counts['orders']}"
    assert order_items_count > 0
    assert counts["campaigns"] > 0
    assert counts["offers"] > 0
    assert counts["policies"] == 1


def test_seed_relationships_have_no_orphans(seeded_test_db):
    engine = seeded_test_db
    with engine.connect() as conn:
        orphan_items = conn.execute(text("""
            SELECT count(*) FROM order_items oi LEFT JOIN orders o ON oi.order_id = o.id WHERE o.id IS NULL
        """)).scalar()
        orphan_orders = conn.execute(text("""
            SELECT count(*) FROM orders o LEFT JOIN customers c ON o.customer_id = c.id WHERE c.id IS NULL
        """)).scalar()
        orphan_payments = conn.execute(text("""
            SELECT count(*) FROM payments p LEFT JOIN orders o ON p.order_id = o.id WHERE o.id IS NULL
        """)).scalar()
    assert orphan_items == 0
    assert orphan_orders == 0
    assert orphan_payments == 0


def test_seed_monetary_reconciliation_holds(seeded_test_db):
    """The DB CHECK constraints should already guarantee this, but verify
    directly as a data-quality assertion independent of the constraint."""
    engine = seeded_test_db
    with engine.connect() as conn:
        bad_orders = conn.execute(text("""
            SELECT count(*) FROM orders
            WHERE total != subtotal - discount_amount + shipping_amount + tax_amount
        """)).scalar()
        bad_items = conn.execute(text("""
            SELECT count(*) FROM order_items WHERE line_total != quantity * unit_price
        """)).scalar()
    assert bad_orders == 0
    assert bad_items == 0


def test_seed_monetary_values_are_numeric_not_float(seeded_test_db):
    engine = seeded_test_db
    with engine.connect() as conn:
        row = conn.execute(text("SELECT total FROM orders LIMIT 1")).first()
    assert isinstance(row[0], Decimal), f"Expected Decimal from NUMERIC column, got {type(row[0])}"


def test_seed_customer_segments_present_and_distributed(seeded_test_db):
    engine = seeded_test_db
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT segment, count(*) FROM customers WHERE merchant_id = :mid GROUP BY segment
        """), {"mid": MERCHANT_ID}).all()
    segment_counts = {r[0]: r[1] for r in rows}
    for expected_segment in ["NEW", "ACTIVE", "AT_RISK", "CHURNED", "VIP"]:
        assert expected_segment in segment_counts, f"Missing segment {expected_segment} in seeded data"
        assert segment_counts[expected_segment] > 0


def test_seed_produces_abandoned_carts_and_at_risk_customers(seeded_test_db):
    """Sanity-check the intentional opportunity patterns exist in the data."""
    engine = seeded_test_db
    with engine.connect() as conn:
        abandoned = conn.execute(text("""
            SELECT count(*) FROM orders WHERE merchant_id = :mid AND status = 'CART_ABANDONED'
        """), {"mid": MERCHANT_ID}).scalar()
        at_risk_with_history = conn.execute(text("""
            SELECT count(*) FROM customers
            WHERE merchant_id = :mid AND segment = 'AT_RISK' AND lifetime_value > 0
        """), {"mid": MERCHANT_ID}).scalar()
        cross_sell_relations = conn.execute(text("""
            SELECT count(*) FROM product_relations WHERE relation_type = 'CROSS_SELL'
        """)).scalar()
    assert abandoned > 0, "Expected at least some abandoned-cart orders"
    assert at_risk_with_history > 0, "Expected at-risk customers with real purchase history"
    assert cross_sell_relations > 0, "Expected at least some cross-sell product relations"


def test_seed_does_not_create_opportunity_or_agent_rows(migrated_test_db):
    """
    The SEED SCRIPT itself must never create opportunity/agent rows --
    that is the detection engine's job (Phase 5) and the agent's job
    (Phase 6), not seeding's.

    This re-runs the seed script here (rather than relying on the
    session-scoped `seeded_test_db` fixture's original run) because by
    the time this test executes, other tests in the same session may
    have legitimately populated real opportunities for this merchant
    via the Phase 5 detection engine (which runs on every
    GET /api/opportunities call). The seed script's reset step deletes
    the merchant and cascades away everything owned by it -- including
    those opportunities -- before recreating it fresh, so checking
    immediately after a fresh seed run correctly isolates "did seeding
    itself create these rows" from "did something else create them
    earlier in this session".
    """
    env = {**os.environ, "DATABASE_URL": migrated_test_db}
    result = subprocess.run(
        [sys.executable, "-m", "app.seed.seed_database"],
        cwd=str(BACKEND_DIR), env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, f"seed run failed:\n{result.stdout}\n{result.stderr}"

    engine = create_engine(migrated_test_db)
    try:
        with engine.connect() as conn:
            opportunities = conn.execute(
                text("SELECT count(*) FROM opportunities WHERE merchant_id = :mid"), {"mid": MERCHANT_ID}
            ).scalar()
            agent_actions = conn.execute(text("""
                SELECT count(*) FROM agent_actions aa
                JOIN agent_sessions ags ON aa.session_id = ags.id
                WHERE ags.merchant_id = :mid
            """), {"mid": MERCHANT_ID}).scalar()
    finally:
        engine.dispose()
    assert opportunities == 0
    assert agent_actions == 0


def test_seed_is_idempotent_by_reset(migrated_test_db):
    """
    Running the seed twice must not accumulate duplicates -- record
    counts (and the exact set of row ids, since ids are derived from a
    fixed RNG seed) must be identical after a second run.
    """
    env = {**os.environ, "DATABASE_URL": migrated_test_db}

    def run_seed_once():
        result = subprocess.run(
            [sys.executable, "-m", "app.seed.seed_database"],
            cwd=str(BACKEND_DIR), env=env, capture_output=True, text=True,
        )
        assert result.returncode == 0, f"seed run failed:\n{result.stdout}\n{result.stderr}"

    run_seed_once()
    engine = create_engine(migrated_test_db)
    with engine.connect() as conn:
        checksum_1 = conn.execute(text("SELECT md5(string_agg(id::text, ',' ORDER BY id)) FROM customers")).scalar()
        count_1 = conn.execute(text("SELECT count(*) FROM customers")).scalar()

    run_seed_once()
    with engine.connect() as conn:
        checksum_2 = conn.execute(text("SELECT md5(string_agg(id::text, ',' ORDER BY id)) FROM customers")).scalar()
        count_2 = conn.execute(text("SELECT count(*) FROM customers")).scalar()
    engine.dispose()

    assert count_1 == count_2, "Customer count changed between two seed runs -- duplication suspected"
    assert checksum_1 == checksum_2, "Customer id set changed between two seed runs -- not deterministic"

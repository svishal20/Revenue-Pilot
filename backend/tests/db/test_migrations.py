"""
Verifies alembic upgrade head / downgrade base against a REAL PostgreSQL
database (TEST_DATABASE_URL). Skipped (not silently passed) if Postgres
is unreachable — see conftest.postgres_available.
"""
import pytest
from sqlalchemy import create_engine, inspect, text

pytestmark = pytest.mark.db

EXPECTED_TABLES = {
    "merchants", "users", "customers", "products", "product_relations",
    "orders", "order_items", "payments", "campaigns", "campaign_targets",
    "offers", "policies", "agent_sessions", "agent_actions",
    "agent_tool_calls", "audit_logs", "opportunities", "alembic_version",
}


def test_migration_creates_expected_tables(migrated_test_db):
    engine = create_engine(migrated_test_db)
    try:
        inspector = inspect(engine)
        actual_tables = set(inspector.get_table_names())
        missing = EXPECTED_TABLES - actual_tables
        assert not missing, f"Migration did not create expected tables: {missing}"
    finally:
        engine.dispose()


def test_migration_creates_expected_enum_types(migrated_test_db):
    engine = create_engine(migrated_test_db)
    try:
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT typname FROM pg_type WHERE typtype = 'e'")).all()
        enum_names = {r[0] for r in rows}
        expected = {
            "user_role", "customer_segment", "margin_band", "relation_type",
            "order_status", "payment_status", "campaign_type", "campaign_status",
            "campaign_target_status", "discount_type", "opportunity_type",
            "risk_level", "action_status", "tool_call_status", "actor_type",
        }
        missing = expected - enum_names
        assert not missing, f"Migration did not create expected enum types: {missing}"
    finally:
        engine.dispose()


def test_order_items_product_fk_is_cascade(migrated_test_db):
    """
    Regression test for the FK bug found during Phase 2 verification:
    order_items.product_id must be ON DELETE CASCADE (not RESTRICT) so
    that deleting a merchant fully cascades and the seed's reset
    strategy works.
    """
    engine = create_engine(migrated_test_db)
    try:
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT confdeltype FROM pg_constraint
                WHERE conname = 'order_items_product_id_fkey'
            """)).first()
        assert row is not None, "Expected FK constraint order_items_product_id_fkey not found"
        assert row[0] == "c", f"Expected ON DELETE CASCADE ('c'), got confdeltype={row[0]!r}"
    finally:
        engine.dispose()

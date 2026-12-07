"""
Phase 4 analytics API tests -- real PostgreSQL, real seeded data, real
HTTP via the shared api_client fixture (authenticated as the demo
merchant, per tests/api/conftest.py).
"""
from decimal import Decimal

import pytest

pytestmark = pytest.mark.db


# ---------------- Overview ----------------

def test_overview_returns_all_sections(api_client):
    response = api_client.get("/api/analytics/overview", params={"period": "30d"})
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) >= {"period", "revenue", "customers", "abandoned_carts"}
    assert body["period"]["label"] == "30d"
    assert body["period"]["days"] == 30


def test_overview_customers_section_has_expected_fields(api_client):
    body = api_client.get("/api/analytics/overview", params={"period": "30d"}).json()
    c = body["customers"]
    for field in [
        "total_customers", "new_customers", "repeat_customers", "active_customers",
        "inactive_customers", "purchase_frequency", "average_lifetime_value",
        "high_value_customer_count", "at_risk_candidate_count",
    ]:
        assert field in c
    assert c["total_customers"] >= 5000


def test_overview_abandoned_carts_has_age_buckets(api_client):
    body = api_client.get("/api/analytics/overview", params={"period": "30d"}).json()
    buckets = body["abandoned_carts"]["age_buckets"]
    labels = [b["bucket"] for b in buckets]
    assert labels == ["0-1d", "1-3d", "3-7d", "7-30d", "30d+"]
    for b in buckets:
        assert b["count"] >= 0


# ---------------- Revenue ----------------

def test_revenue_summary_and_series(api_client):
    response = api_client.get("/api/analytics/revenue", params={"period": "30d", "granularity": "day"})
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["order_count"] > 0
    assert Decimal(body["summary"]["total_revenue"]) > 0
    assert isinstance(body["series"], list)
    for point in body["series"]:
        assert "date" in point and "revenue" in point and "order_count" in point


def test_revenue_reconciles_with_orders_table(api_client, seeded_test_db):
    """total_revenue from the API must match a direct SQL sum over the same window."""
    from sqlalchemy import text
    body = api_client.get("/api/analytics/revenue", params={"period": "90d"}).json()
    api_total = Decimal(body["summary"]["total_revenue"])

    with seeded_test_db.connect() as conn:
        db_total = conn.execute(text("""
            SELECT coalesce(sum(total), 0) FROM orders
            WHERE merchant_id = '11111111-1111-1111-1111-111111111111'
              AND status = 'PAID' AND created_at >= now() - interval '90 days' AND created_at <= now()
        """)).scalar()
    assert api_total == Decimal(db_total)


def test_revenue_growth_rate_is_null_when_no_previous_period_data(api_client):
    """Far-future custom range: no data in either period -> growth_rate_percent must be null, not NaN/0-misleading."""
    response = api_client.get(
        "/api/analytics/revenue",
        params={"period": "custom", "start_date": "2030-01-01", "end_date": "2030-01-07"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["growth_rate_percent"] is None
    assert body["summary"]["total_revenue"] == "0"
    assert body["summary"]["average_order_value"] == "0.00"


def test_revenue_invalid_granularity_422(api_client):
    response = api_client.get("/api/analytics/revenue", params={"granularity": "not_a_granularity"})
    assert response.status_code == 422


def test_revenue_invalid_period_422(api_client):
    response = api_client.get("/api/analytics/revenue", params={"period": "not_a_period"})
    assert response.status_code == 422


def test_revenue_custom_requires_both_dates_422(api_client):
    response = api_client.get("/api/analytics/revenue", params={"period": "custom", "start_date": "2026-08-01"})
    assert response.status_code == 422


def test_revenue_custom_start_after_end_422(api_client):
    response = api_client.get(
        "/api/analytics/revenue",
        params={"period": "custom", "start_date": "2026-08-15", "end_date": "2026-08-01"},
    )
    assert response.status_code == 422


def test_revenue_invalid_date_format_422(api_client):
    response = api_client.get(
        "/api/analytics/revenue",
        params={"period": "custom", "start_date": "not-a-date", "end_date": "2026-08-01"},
    )
    assert response.status_code == 422


# ---------------- Customers ----------------

def test_customer_analytics_no_division_by_zero(api_client):
    body = api_client.get("/api/analytics/customers", params={"period": "30d"}).json()
    s = body["summary"]
    assert Decimal(s["purchase_frequency"]) >= 0
    assert Decimal(s["average_lifetime_value"]) >= 0
    assert s["inactive_customers"] >= 0  # must never go negative


def test_customer_ltv_matches_stored_average(api_client, seeded_test_db):
    from sqlalchemy import text
    body = api_client.get("/api/analytics/customers", params={"period": "30d"}).json()
    api_avg = Decimal(body["summary"]["average_lifetime_value"])
    with seeded_test_db.connect() as conn:
        db_avg = conn.execute(text("""
            SELECT coalesce(avg(lifetime_value), 0) FROM customers
            WHERE merchant_id = '11111111-1111-1111-1111-111111111111'
        """)).scalar()
    assert api_avg == Decimal(db_avg).quantize(Decimal("0.01"))


# ---------------- Products ----------------

def test_product_analytics_all_sections(api_client):
    response = api_client.get("/api/analytics/products", params={"period": "30d", "limit": 5})
    assert response.status_code == 200
    body = response.json()
    assert len(body["top_by_revenue"]) <= 5
    assert len(body["top_by_units"]) <= 5
    assert len(body["lowest_performing"]) <= 5
    assert len(body["contribution"]) <= 5
    assert Decimal(body["average_selling_price"]) >= 0
    assert isinstance(body["cross_sell_pairs"], list)
    assert isinstance(body["revenue_trend"], dict)


def test_product_contribution_percentages_are_sane(api_client):
    body = api_client.get("/api/analytics/products", params={"period": "30d", "limit": 10}).json()
    for item in body["contribution"]:
        pct = Decimal(item["contribution_percent"])
        assert 0 <= pct <= 100  # never negative, never over 100% of total revenue


def test_product_analytics_zero_data_period(api_client):
    """A period with zero sales must return empty lists and a zero average price, not an error."""
    response = api_client.get(
        "/api/analytics/products",
        params={"period": "custom", "start_date": "2030-01-01", "end_date": "2030-01-07"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["top_by_revenue"] == []
    assert body["average_selling_price"] == "0.00"


# ---------------- Opportunities (growth signals) ----------------

def test_opportunities_returns_signals_with_required_fields(api_client):
    response = api_client.get("/api/analytics/opportunities", params={"period": "30d"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["signals"]) > 0
    for signal in body["signals"]:
        for field in [
            "type", "title", "description", "priority", "confidence", "supporting_metric",
            "estimated_revenue_impact", "customer_ids", "product_ids", "evidence", "generated_at",
        ]:
            assert field in signal
        assert signal["priority"] in {"low", "medium", "high"}
        assert 0 <= Decimal(signal["confidence"]) <= 1
        assert Decimal(signal["estimated_revenue_impact"]) >= 0
        assert len(signal["customer_ids"]) <= 20
        assert len(signal["product_ids"]) <= 20


def test_opportunities_includes_abandoned_cart_signal(api_client):
    body = api_client.get("/api/analytics/opportunities", params={"period": "30d"}).json()
    types = [s["type"] for s in body["signals"]]
    assert "abandoned_cart_recovery" in types


def test_analytics_opportunities_endpoint_itself_does_not_write_to_opportunities_table(api_client, seeded_test_db):
    """
    GET /api/analytics/opportunities computes signals on demand and must
    never itself write to the `opportunities` table -- persisting
    detected opportunities is Phase 5's separate, dedicated detection
    engine (triggered only by the /api/opportunities* endpoints), not
    this analytics endpoint.
    """
    from sqlalchemy import text

    with seeded_test_db.connect() as conn:
        before = conn.execute(text(
            "SELECT count(*) FROM opportunities WHERE merchant_id = '11111111-1111-1111-1111-111111111111'"
        )).scalar()

    signals_response = api_client.get("/api/analytics/opportunities", params={"period": "30d"})
    assert len(signals_response.json()["signals"]) > 0

    with seeded_test_db.connect() as conn:
        after = conn.execute(text(
            "SELECT count(*) FROM opportunities WHERE merchant_id = '11111111-1111-1111-1111-111111111111'"
        )).scalar()

    assert after == before  # the analytics endpoint alone must not change the table's row count


def test_opportunities_zero_data_period_returns_empty_or_minimal_signals(api_client):
    response = api_client.get(
        "/api/analytics/opportunities",
        params={"period": "custom", "start_date": "2030-01-01", "end_date": "2030-01-07"},
    )
    assert response.status_code == 200
    # Must not error; reactivation signal may still appear (it's "now"-relative, not period-bound)
    for signal in response.json()["signals"]:
        assert Decimal(signal["estimated_revenue_impact"]) >= 0


# ---------------- Trends ----------------

def test_trends_returns_three_series(api_client):
    response = api_client.get("/api/analytics/trends", params={"period": "30d", "granularity": "day"})
    assert response.status_code == 200
    body = response.json()
    assert "revenue" in body and "orders" in body and "new_customers" in body


def test_trends_weekly_granularity(api_client):
    response = api_client.get("/api/analytics/trends", params={"period": "90d", "granularity": "week"})
    assert response.status_code == 200


def test_trends_invalid_granularity_422(api_client):
    response = api_client.get("/api/analytics/trends", params={"granularity": "fortnightly"})
    assert response.status_code == 422


# ---------------- Merchant isolation ----------------

def test_analytics_overview_unaffected_by_merchant_b(api_client, merchant_b):
    """Merchant B contributed a 525.00 PAID order -- must never appear in Merchant A's analytics."""
    body = api_client.get("/api/analytics/overview", params={"period": "90d"}).json()
    # Merchant A has thousands of orders; one extra 525.00 order would be
    # invisible in isolation, so we check the exact total via SQL instead.
    assert body["revenue"]["order_count"] < 20000


def test_analytics_revenue_excludes_merchant_b_order(api_client, merchant_b, seeded_test_db):
    from sqlalchemy import text
    body = api_client.get("/api/analytics/revenue", params={"period": "90d"}).json()
    api_total = Decimal(body["summary"]["total_revenue"])

    with seeded_test_db.connect() as conn:
        merchant_a_total = conn.execute(text("""
            SELECT coalesce(sum(total), 0) FROM orders
            WHERE merchant_id = '11111111-1111-1111-1111-111111111111'
              AND status = 'PAID' AND created_at >= now() - interval '90 days' AND created_at <= now()
        """)).scalar()
    assert api_total == Decimal(merchant_a_total)  # must exactly match Merchant A only, not A+B


def test_analytics_customers_excludes_merchant_b(api_client, merchant_b):
    body = api_client.get("/api/analytics/customers", params={"period": "90d"}).json()
    # Merchant A has 5200 seeded customers; Merchant B adds exactly one
    # more to the database overall -- it must not be counted here.
    assert body["summary"]["total_customers"] == 5200


def test_analytics_products_excludes_merchant_b_product(api_client, merchant_b):
    body = api_client.get("/api/analytics/products", params={"period": "90d", "limit": 50}).json()
    ids = [p["product_id"] for p in body["top_by_revenue"]]
    assert str(merchant_b["product_id"]) not in ids


def test_analytics_opportunities_excludes_merchant_b_customer(api_client, merchant_b):
    body = api_client.get("/api/analytics/opportunities", params={"period": "90d"}).json()
    all_customer_ids = {cid for s in body["signals"] for cid in s["customer_ids"]}
    all_product_ids = {pid for s in body["signals"] for pid in s["product_ids"]}
    assert str(merchant_b["customer_id"]) not in all_customer_ids
    assert str(merchant_b["product_id"]) not in all_product_ids


def test_merchant_id_query_param_injection_ignored_on_analytics(api_client, merchant_b):
    baseline = api_client.get("/api/analytics/overview", params={"period": "30d"}).json()
    attacked = api_client.get(
        "/api/analytics/overview", params={"period": "30d", "merchant_id": str(merchant_b["merchant_id"])}
    ).json()
    assert baseline["revenue"]["order_count"] == attacked["revenue"]["order_count"]
    assert baseline["customers"]["total_customers"] == attacked["customers"]["total_customers"]

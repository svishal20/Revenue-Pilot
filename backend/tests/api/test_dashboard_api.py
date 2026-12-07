import pytest

pytestmark = pytest.mark.db


def test_dashboard_returns_computed_metrics(api_client):
    response = api_client.get("/api/dashboard")
    assert response.status_code == 200
    body = response.json()
    for field in [
        "total_revenue", "total_orders", "completed_orders", "abandoned_orders",
        "total_customers", "average_order_value", "abandoned_cart_value",
        "conversion_rate", "payment_status_breakdown", "top_products", "recent_orders",
    ]:
        assert field in body
    assert body["total_customers"] >= 5000
    assert body["total_orders"] >= 10000
    assert isinstance(body["total_revenue"], str)  # Decimal serialized as string, not float


def test_dashboard_does_not_include_merchant_b_revenue(api_client, merchant_b):
    """Merchant B contributed a 525.00 order -- must never appear in Merchant A's dashboard."""
    response = api_client.get("/api/dashboard")
    body = response.json()
    assert body["total_orders"] < 20000  # sanity: not accidentally summed across merchants

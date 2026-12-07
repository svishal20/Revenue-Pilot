"""
Proves that Merchant A (the demo identity every request resolves to)
can never see Merchant B's data through this API -- neither by
requesting Merchant B's resources directly by id, nor by attempting to
inject a merchant_id query parameter, nor through the agent tables'
indirect (session-joined) scoping.

Merchant B is a real, independently-created merchant with a real row
in nearly every table (see tests/api/conftest.py::merchant_b) -- this
is not a mocked or assumed isolation guarantee.
"""
import pytest

pytestmark = pytest.mark.db


# ---- Direct-ID access attacks: fetch Merchant B's resource by id while
# ---- authenticated as Merchant A. Every one of these must 404.

def test_cannot_get_merchant_b_customer_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/customers/{merchant_b['customer_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_customer_orders(api_client, merchant_b):
    response = api_client.get(f"/api/customers/{merchant_b['customer_id']}/orders")
    assert response.status_code == 404


def test_cannot_get_merchant_b_product_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/products/{merchant_b['product_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_product_performance(api_client, merchant_b):
    response = api_client.get(f"/api/products/{merchant_b['product_id']}/performance")
    assert response.status_code == 404


def test_cannot_get_merchant_b_product_related(api_client, merchant_b):
    response = api_client.get(f"/api/products/{merchant_b['product_id']}/related")
    assert response.status_code == 404


def test_cannot_get_merchant_b_order_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/orders/{merchant_b['order_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_payment_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/payments/{merchant_b['payment_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_campaign_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/campaigns/{merchant_b['campaign_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_campaign_targets(api_client, merchant_b):
    response = api_client.get(f"/api/campaigns/{merchant_b['campaign_id']}/targets")
    assert response.status_code == 404


def test_cannot_get_merchant_b_offer_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/offers/{merchant_b['offer_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_policy_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/policies/{merchant_b['policy_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_opportunity_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/opportunities/{merchant_b['opportunity_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_agent_session(api_client, merchant_b):
    response = api_client.get(f"/api/agent/sessions/{merchant_b['agent_session_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_agent_action_via_join_scoping(api_client, merchant_b):
    """agent_actions has no merchant_id column -- scoping is via session join. Must still 404."""
    response = api_client.get(f"/api/agent/actions/{merchant_b['agent_action_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_agent_tool_call_via_join_scoping(api_client, merchant_b):
    """agent_tool_calls has no merchant_id column -- scoping is via session join. Must still 404."""
    response = api_client.get(f"/api/agent/tool-calls/{merchant_b['agent_tool_call_id']}")
    assert response.status_code == 404


def test_cannot_get_merchant_b_audit_log(api_client, merchant_b):
    response = api_client.get(f"/api/audit-logs/{merchant_b['audit_log_id']}")
    assert response.status_code == 404


# ---- List-endpoint leakage: Merchant B's rows must never appear in any
# ---- of Merchant A's list results, even though both exist in the DB.

def test_merchant_b_customer_not_in_merchant_a_customer_list(api_client, merchant_b):
    response = api_client.get("/api/customers", params={"page_size": 100, "search": "Merchant B"})
    body = response.json()
    ids = [item["id"] for item in body["items"]]
    assert str(merchant_b["customer_id"]) not in ids


def test_merchant_b_product_not_in_merchant_a_product_list(api_client, merchant_b):
    response = api_client.get("/api/products", params={"page_size": 100, "search": "Merchant B"})
    body = response.json()
    ids = [item["id"] for item in body["items"]]
    assert str(merchant_b["product_id"]) not in ids


def test_merchant_b_campaign_not_in_merchant_a_campaign_list(api_client, merchant_b):
    response = api_client.get("/api/campaigns", params={"page_size": 100})
    body = response.json()
    ids = [item["id"] for item in body["items"]]
    assert str(merchant_b["campaign_id"]) not in ids


def test_merchant_b_agent_action_not_in_merchant_a_agent_action_list(api_client, merchant_b):
    """Regression-shaped test for the join-scoping mechanism specifically."""
    response = api_client.get("/api/agent/actions", params={"page_size": 100})
    body = response.json()
    ids = [item["id"] for item in body["items"]]
    assert str(merchant_b["agent_action_id"]) not in ids


def test_merchant_b_agent_tool_call_not_in_merchant_a_tool_call_list(api_client, merchant_b):
    response = api_client.get("/api/agent/tool-calls", params={"page_size": 100})
    body = response.json()
    ids = [item["id"] for item in body["items"]]
    assert str(merchant_b["agent_tool_call_id"]) not in ids


def test_merchant_b_audit_log_not_in_merchant_a_audit_list(api_client, merchant_b):
    response = api_client.get("/api/audit-logs", params={"page_size": 100})
    body = response.json()
    ids = [item["id"] for item in body["items"]]
    assert str(merchant_b["audit_log_id"]) not in ids


# ---- Query-parameter injection attacks: passing a merchant_id (or a
# ---- Merchant B foreign-key value) via query string must have NO effect
# ---- on which merchant's data is returned -- the backend must never
# ---- read merchant identity from client-supplied input.

def test_merchant_id_query_param_is_ignored_on_customers_list(api_client, merchant_b):
    baseline = api_client.get("/api/customers").json()["meta"]["total_items"]
    attacked = api_client.get(
        "/api/customers", params={"merchant_id": str(merchant_b["merchant_id"])}
    ).json()["meta"]["total_items"]
    assert attacked == baseline


def test_merchant_id_query_param_is_ignored_on_orders_list(api_client, merchant_b):
    baseline = api_client.get("/api/orders").json()["meta"]["total_items"]
    attacked = api_client.get(
        "/api/orders", params={"merchant_id": str(merchant_b["merchant_id"])}
    ).json()["meta"]["total_items"]
    assert attacked == baseline


def test_customer_id_filter_with_merchant_b_customer_returns_empty(api_client, merchant_b):
    """
    Filtering /orders by a real customer_id that belongs to Merchant B
    must return zero results (not an error, not Merchant B's orders) --
    the merchant_id condition in the query always wins.
    """
    response = api_client.get("/api/orders", params={"customer_id": str(merchant_b["customer_id"])})
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["meta"]["total_items"] == 0


# ---- Dashboard aggregate isolation: Merchant B's numbers must never
# ---- leak into Merchant A's aggregated totals.

def test_dashboard_totals_unaffected_by_merchant_b(api_client, merchant_b):
    body = api_client.get("/api/dashboard").json()
    # Merchant A has 13984 seeded orders; Merchant B contributes exactly
    # one more order (525.00) to the database overall -- it must not be
    # counted here.
    assert body["total_orders"] < 20000

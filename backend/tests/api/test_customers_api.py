import uuid

import pytest

pytestmark = pytest.mark.db


def test_list_customers_default_pagination(api_client):
    response = api_client.get("/api/customers")
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 20
    assert body["meta"]["page"] == 1
    assert body["meta"]["page_size"] == 20
    assert body["meta"]["total_items"] >= 5000


def test_list_customers_search(api_client):
    response = api_client.get("/api/customers", params={"search": "aarav", "page_size": 5})
    assert response.status_code == 200
    body = response.json()
    for item in body["items"]:
        assert "aarav" in item["name"].lower() or "aarav" in item["email"].lower()


def test_get_customer_detail(api_client):
    listing = api_client.get("/api/customers", params={"page_size": 1}).json()
    customer_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/customers/{customer_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == customer_id
    assert "lifetime_value" in body
    assert "segment" in body


def test_get_customer_orders(api_client):
    listing = api_client.get("/api/customers", params={"page_size": 1}).json()
    customer_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/customers/{customer_id}/orders")
    assert response.status_code == 200
    body = response.json()
    assert "items" in body and "meta" in body


def test_get_customer_404(api_client):
    response = api_client.get(f"/api/customers/{uuid.uuid4()}")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"


def test_get_customer_invalid_uuid_returns_422(api_client):
    response = api_client.get("/api/customers/not-a-uuid")
    assert response.status_code == 422


def test_list_customers_invalid_segment_returns_422(api_client):
    response = api_client.get("/api/customers", params={"segment": "not_a_real_segment"})
    assert response.status_code == 422

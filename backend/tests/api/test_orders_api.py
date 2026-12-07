import uuid

import pytest

pytestmark = pytest.mark.db


def test_list_orders(api_client):
    response = api_client.get("/api/orders", params={"page_size": 5})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 5
    assert body["meta"]["total_items"] >= 10000


def test_list_orders_filter_by_status(api_client):
    response = api_client.get("/api/orders", params={"status": "paid", "page_size": 5})
    assert response.status_code == 200
    body = response.json()
    for item in body["items"]:
        assert item["status"] == "paid"


def test_list_orders_invalid_status_422(api_client):
    response = api_client.get("/api/orders", params={"status": "not_a_status"})
    assert response.status_code == 422


def test_get_order_detail_includes_items(api_client):
    listing = api_client.get("/api/orders", params={"page_size": 1}).json()
    order_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/orders/{order_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == order_id
    assert "items" in body
    assert isinstance(body["items"], list)
    if body["items"]:
        item = body["items"][0]
        assert "product_name" in item
        assert "line_total" in item


def test_get_order_404(api_client):
    response = api_client.get(f"/api/orders/{uuid.uuid4()}")
    assert response.status_code == 404

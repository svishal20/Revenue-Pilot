import uuid

import pytest

pytestmark = pytest.mark.db


def test_list_products(api_client):
    response = api_client.get("/api/products", params={"page_size": 5})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 5
    assert body["meta"]["total_items"] >= 500


def test_get_product_detail(api_client):
    listing = api_client.get("/api/products", params={"page_size": 1}).json()
    product_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/products/{product_id}")
    assert response.status_code == 200
    assert response.json()["id"] == product_id


def test_get_product_performance(api_client):
    listing = api_client.get("/api/products", params={"page_size": 1}).json()
    product_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/products/{product_id}/performance")
    assert response.status_code == 200
    body = response.json()
    for field in ["total_quantity_sold", "total_revenue", "order_count", "orders_last_30_days", "orders_prior_30_days"]:
        assert field in body


def test_get_product_related(api_client):
    listing = api_client.get("/api/products", params={"page_size": 1}).json()
    product_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/products/{product_id}/related")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_product_404(api_client):
    response = api_client.get(f"/api/products/{uuid.uuid4()}")
    assert response.status_code == 404

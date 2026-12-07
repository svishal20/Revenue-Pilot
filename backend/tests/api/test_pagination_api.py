import pytest

pytestmark = pytest.mark.db


def test_default_pagination(api_client):
    response = api_client.get("/api/customers")
    body = response.json()
    assert body["meta"]["page"] == 1
    assert body["meta"]["page_size"] == 20


def test_custom_page_size(api_client):
    response = api_client.get("/api/customers", params={"page_size": 50})
    body = response.json()
    assert len(body["items"]) == 50
    assert body["meta"]["page_size"] == 50


def test_page_beyond_available_data_returns_empty_not_error(api_client):
    response = api_client.get("/api/customers", params={"page": 99999})
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["meta"]["total_items"] > 0  # total is still accurate


def test_maximum_page_size_allowed(api_client):
    response = api_client.get("/api/customers", params={"page_size": 100})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 100


def test_page_size_over_maximum_rejected(api_client):
    response = api_client.get("/api/customers", params={"page_size": 101})
    assert response.status_code == 422


def test_page_zero_rejected(api_client):
    response = api_client.get("/api/customers", params={"page": 0})
    assert response.status_code == 422


def test_negative_page_rejected(api_client):
    response = api_client.get("/api/customers", params={"page": -1})
    assert response.status_code == 422


def test_non_integer_page_rejected(api_client):
    response = api_client.get("/api/customers", params={"page": "abc"})
    assert response.status_code == 422


def test_non_integer_page_size_rejected(api_client):
    response = api_client.get("/api/customers", params={"page_size": "abc"})
    assert response.status_code == 422


def test_zero_page_size_rejected(api_client):
    response = api_client.get("/api/customers", params={"page_size": 0})
    assert response.status_code == 422

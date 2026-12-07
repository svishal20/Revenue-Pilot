import uuid

import pytest

pytestmark = pytest.mark.db


def test_list_payments(api_client):
    response = api_client.get("/api/payments", params={"page_size": 5})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 5


def test_list_payments_never_exposes_idempotency_key_or_webhook_ref(api_client):
    response = api_client.get("/api/payments", params={"page_size": 5})
    body = response.json()
    for item in body["items"]:
        assert "idempotency_key" not in item
        assert "raw_webhook_ref" not in item


def test_get_payment_detail(api_client):
    listing = api_client.get("/api/payments", params={"page_size": 1}).json()
    payment_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/payments/{payment_id}")
    assert response.status_code == 200
    assert response.json()["id"] == payment_id


def test_get_payment_404(api_client):
    response = api_client.get(f"/api/payments/{uuid.uuid4()}")
    assert response.status_code == 404


# ---------------- Phase 14: recovery-opportunities ----------------

def test_recovery_opportunities_returns_ranked_real_candidates(api_client):
    response = api_client.get("/api/payments/recovery-opportunities", params={"limit": 5})
    assert response.status_code == 200
    body = response.json()
    assert len(body) <= 5
    assert len(body) >= 1
    scores = [float(c["recovery_score"]) for c in body]
    assert scores == sorted(scores, reverse=True)
    for candidate in body:
        assert float(candidate["amount"]) >= 0


def test_recovery_opportunities_respects_limit(api_client):
    body = api_client.get("/api/payments/recovery-opportunities", params={"limit": 2}).json()
    assert len(body) <= 2


def test_recovery_opportunities_rejects_out_of_range_limit(api_client):
    assert api_client.get("/api/payments/recovery-opportunities", params={"limit": 0}).status_code == 422
    assert api_client.get("/api/payments/recovery-opportunities", params={"limit": 51}).status_code == 422


def test_recovery_opportunities_route_does_not_shadow_payment_by_id(api_client):
    """'/recovery-opportunities' must never be swallowed by the '/{payment_id}' route."""
    response = api_client.get("/api/payments/recovery-opportunities")
    assert response.status_code == 200
    assert isinstance(response.json(), list)

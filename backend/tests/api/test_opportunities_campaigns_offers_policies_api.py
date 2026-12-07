import uuid

import pytest

pytestmark = pytest.mark.db


def test_list_opportunities_populated_by_detection_engine(api_client):
    """
    As of Phase 5, GET /api/opportunities runs the detection engine
    before reading, so the demo merchant (which has real abandoned
    carts, at-risk customers, etc. in the seeded data) legitimately has
    real, non-empty opportunities. See tests/api/test_opportunities_detection_api.py
    for the full Phase 5 test suite.
    """
    response = api_client.get("/api/opportunities")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["total_items"] > 0


def test_get_opportunity_404(api_client):
    response = api_client.get(f"/api/opportunities/{uuid.uuid4()}")
    assert response.status_code == 404


def test_list_campaigns(api_client):
    response = api_client.get("/api/campaigns", params={"page_size": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["total_items"] > 0


def test_get_campaign_detail_and_targets(api_client):
    listing = api_client.get("/api/campaigns", params={"page_size": 1}).json()
    campaign_id = listing["items"][0]["id"]
    detail = api_client.get(f"/api/campaigns/{campaign_id}")
    assert detail.status_code == 200

    targets = api_client.get(f"/api/campaigns/{campaign_id}/targets")
    assert targets.status_code == 200
    assert "items" in targets.json()


def test_get_campaign_404(api_client):
    response = api_client.get(f"/api/campaigns/{uuid.uuid4()}")
    assert response.status_code == 404


def test_list_offers(api_client):
    response = api_client.get("/api/offers")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["total_items"] > 0


def test_get_offer_404(api_client):
    response = api_client.get(f"/api/offers/{uuid.uuid4()}")
    assert response.status_code == 404


def test_get_policy(api_client):
    response = api_client.get("/api/policies")
    assert response.status_code == 200
    body = response.json()
    assert "max_discount_percent" in body
    assert "approval_required" in body


def test_get_policy_by_id_404_for_random_id(api_client):
    response = api_client.get(f"/api/policies/{uuid.uuid4()}")
    assert response.status_code == 404

"""
Phase 5 opportunity detection engine tests -- real PostgreSQL, real
seeded data, real HTTP via the shared api_client fixture.
"""
import uuid
from decimal import Decimal

import pytest

pytestmark = pytest.mark.db

EXPECTED_TYPES = {
    "abandoned_cart", "reactivation", "declining_product", "strong_product",
    "cross_sell", "upsell", "revenue_growth", "revenue_decline",
}


# ---------------- Generation / types ----------------

def test_detection_populates_opportunities_for_demo_merchant(api_client):
    response = api_client.get("/api/opportunities", params={"page_size": 20})
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["total_items"] > 0
    for item in body["items"]:
        assert item["type"] in EXPECTED_TYPES


def test_detection_generates_multiple_opportunity_types(api_client):
    body = api_client.get("/api/opportunities", params={"page_size": 20}).json()
    types_seen = {item["type"] for item in body["items"]}
    assert len(types_seen) >= 5  # the seeded dataset is rich enough to trigger most signal types


def test_detection_includes_abandoned_cart_opportunity(api_client):
    body = api_client.get("/api/opportunities", params={"type": "abandoned_cart"}).json()
    assert body["meta"]["total_items"] == 1
    opp = body["items"][0]
    assert opp["estimated_revenue"] is not None
    assert Decimal(opp["estimated_revenue"]) > 0
    assert opp["confidence"] is not None


# ---------------- Field completeness / observed-vs-modeled distinction ----------------

def test_opportunity_has_all_required_fields(api_client):
    body = api_client.get("/api/opportunities", params={"page_size": 20}).json()
    assert len(body["items"]) > 0
    for opp in body["items"]:
        for field in [
            "id", "type", "title", "reasoning", "priority", "confidence",
            "estimated_revenue", "affected_customer_ids", "affected_product_ids",
            "supporting_metrics", "evidence", "recommended_action", "status", "created_at",
            "priority_score", "risk_level", "estimated_cost", "estimated_roi",
        ]:
            assert field in opp
        assert opp["priority"] in {"low", "medium", "high", "critical"}
        assert 0 <= Decimal(opp["confidence"]) <= 1
        assert 0 <= Decimal(opp["priority_score"]) <= 100
        assert Decimal(opp["estimated_revenue"]) >= 0
        assert Decimal(opp["estimated_cost"]) >= 0


def test_opportunity_never_fabricates_cost_or_roi(api_client):
    """No real cost data exists yet -- cost must be honestly 0, ROI must be honestly null, never fabricated."""
    body = api_client.get("/api/opportunities", params={"page_size": 20}).json()
    for opp in body["items"]:
        assert opp["estimated_cost"] == "0.00"
        assert opp["estimated_roi"] is None


def test_opportunity_reasoning_distinguishes_observed_from_modeled(api_client):
    """Cross-sell/upsell opportunities must explicitly flag their impact as modeled, not measured."""
    body = api_client.get("/api/opportunities", params={"type": "cross_sell"}).json()
    if body["meta"]["total_items"] > 0:
        assert "estimate" in body["items"][0]["reasoning"].lower() or "modeled" in body["items"][0]["reasoning"].lower()


# ---------------- Scoring / ranking ----------------

def test_opportunities_sorted_by_priority_by_default(api_client):
    body = api_client.get("/api/opportunities", params={"page_size": 20}).json()
    scores = [Decimal(item["priority_score"]) for item in body["items"]]
    assert scores == sorted(scores, reverse=True)


def test_opportunities_sort_by_impact(api_client):
    body = api_client.get("/api/opportunities", params={"sort_by": "impact", "page_size": 20}).json()
    impacts = [Decimal(item["estimated_revenue"]) for item in body["items"]]
    assert impacts == sorted(impacts, reverse=True)


def test_opportunities_sort_by_confidence(api_client):
    body = api_client.get("/api/opportunities", params={"sort_by": "confidence", "page_size": 20}).json()
    confidences = [Decimal(item["confidence"]) for item in body["items"]]
    assert confidences == sorted(confidences, reverse=True)


def test_opportunities_invalid_sort_by_422(api_client):
    response = api_client.get("/api/opportunities", params={"sort_by": "not_a_sort_option"})
    assert response.status_code == 422


# ---------------- Filters ----------------

def test_filter_by_type(api_client):
    response = api_client.get("/api/opportunities", params={"type": "reactivation"})
    assert response.status_code == 200
    for item in response.json()["items"]:
        assert item["type"] == "reactivation"


def test_filter_by_status(api_client):
    response = api_client.get("/api/opportunities", params={"status": "discovered"})
    assert response.status_code == 200
    for item in response.json()["items"]:
        assert item["status"] == "discovered"


def test_filter_by_priority(api_client):
    response = api_client.get("/api/opportunities", params={"priority": "high"})
    assert response.status_code == 200
    for item in response.json()["items"]:
        assert item["priority"] == "high"


def test_filter_by_invalid_type_422(api_client):
    response = api_client.get("/api/opportunities", params={"type": "not_a_type"})
    assert response.status_code == 422


def test_filter_by_invalid_priority_422(api_client):
    response = api_client.get("/api/opportunities", params={"priority": "urgent"})
    assert response.status_code == 422


def test_filter_by_invalid_status_422(api_client):
    response = api_client.get("/api/opportunities", params={"status": "not_a_status"})
    assert response.status_code == 422


# ---------------- Pagination ----------------

def test_opportunities_pagination_default(api_client):
    response = api_client.get("/api/opportunities")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["page"] == 1
    assert body["meta"]["page_size"] == 20


def test_opportunities_pagination_beyond_data(api_client):
    response = api_client.get("/api/opportunities", params={"page": 9999})
    assert response.status_code == 200
    assert response.json()["items"] == []


# ---------------- Detail / 404 ----------------

def test_get_opportunity_detail(api_client):
    listing = api_client.get("/api/opportunities", params={"page_size": 1}).json()
    opp_id = listing["items"][0]["id"]
    response = api_client.get(f"/api/opportunities/{opp_id}")
    assert response.status_code == 200
    assert response.json()["id"] == opp_id


def test_get_opportunity_404(api_client):
    response = api_client.get(f"/api/opportunities/{uuid.uuid4()}")
    assert response.status_code == 404


def test_get_opportunity_invalid_uuid_422(api_client):
    response = api_client.get("/api/opportunities/not-a-uuid")
    assert response.status_code == 422


# ---------------- Summary ----------------

def test_summary_endpoint(api_client):
    response = api_client.get("/api/opportunities/summary")
    assert response.status_code == 200
    body = response.json()
    for field in ["total_opportunities", "by_priority", "by_type", "by_status",
                  "total_estimated_revenue_impact", "top_opportunities"]:
        assert field in body
    assert body["total_opportunities"] > 0
    assert Decimal(body["total_estimated_revenue_impact"]) >= 0
    assert len(body["top_opportunities"]) <= 5


def test_summary_by_priority_counts_reconcile_with_total(api_client):
    body = api_client.get("/api/opportunities/summary").json()
    assert sum(body["by_priority"].values()) == body["total_opportunities"]


def test_summary_top_opportunities_sorted_by_priority_score(api_client):
    body = api_client.get("/api/opportunities/summary").json()
    scores = [Decimal(o["priority_score"]) for o in body["top_opportunities"]]
    assert scores == sorted(scores, reverse=True)


# ---------------- Deduplication / determinism ----------------

def test_repeated_detection_is_idempotent_no_duplicates(api_client):
    """Calling the endpoint multiple times must never accumulate duplicate rows per type."""
    first = api_client.get("/api/opportunities", params={"page_size": 20}).json()
    first_ids = sorted(item["id"] for item in first["items"])
    first_count = first["meta"]["total_items"]

    second = api_client.get("/api/opportunities", params={"page_size": 20}).json()
    second_ids = sorted(item["id"] for item in second["items"])
    second_count = second["meta"]["total_items"]

    assert first_count == second_count
    assert first_ids == second_ids


def test_repeated_detection_updates_in_place_not_new_rows(api_client, seeded_test_db):
    from sqlalchemy import text
    api_client.get("/api/opportunities")  # trigger detection
    api_client.get("/api/opportunities")  # trigger again

    with seeded_test_db.connect() as conn:
        counts = conn.execute(text("""
            SELECT type, count(*) FROM opportunities
            WHERE merchant_id = '11111111-1111-1111-1111-111111111111'
            GROUP BY type
        """)).all()
    for _type, count in counts:
        assert count == 1  # at most one open opportunity per type, enforced by the partial unique index


# ---------------- Merchant isolation ----------------

def test_opportunities_excludes_merchant_b(api_client, merchant_b):
    """Merchant B has its own pre-existing opportunity row (see conftest) -- it must never appear for Merchant A."""
    body = api_client.get("/api/opportunities", params={"page_size": 50}).json()
    ids = [item["id"] for item in body["items"]]
    assert str(merchant_b["opportunity_id"]) not in ids


def test_get_merchant_b_opportunity_by_id_404s(api_client, merchant_b):
    response = api_client.get(f"/api/opportunities/{merchant_b['opportunity_id']}")
    assert response.status_code == 404


def test_summary_excludes_merchant_b(api_client, merchant_b, seeded_test_db):
    from sqlalchemy import text
    api_client.get("/api/opportunities")  # ensure detection has run for merchant A
    body = api_client.get("/api/opportunities/summary").json()

    with seeded_test_db.connect() as conn:
        merchant_a_total = conn.execute(text("""
            SELECT count(*) FROM opportunities WHERE merchant_id = '11111111-1111-1111-1111-111111111111'
        """)).scalar()
    assert body["total_opportunities"] == merchant_a_total  # must exactly match A only, not A+B


def test_merchant_id_query_injection_ignored(api_client, merchant_b):
    baseline = api_client.get("/api/opportunities").json()["meta"]["total_items"]
    attacked = api_client.get(
        "/api/opportunities", params={"merchant_id": str(merchant_b["merchant_id"])}
    ).json()["meta"]["total_items"]
    assert baseline == attacked


def test_detection_engine_never_touches_merchant_b_data(api_client, merchant_b, seeded_test_db):
    """Running detection for Merchant A must not alter Merchant B's pre-existing opportunity row at all."""
    from sqlalchemy import text
    api_client.get("/api/opportunities")  # trigger merchant A's detection

    with seeded_test_db.connect() as conn:
        row = conn.execute(text(
            "SELECT type, status FROM opportunities WHERE id = :id"
        ), {"id": str(merchant_b["opportunity_id"])}).first()
    assert row is not None
    assert row[0] == "ABANDONED_CART"
    assert row[1] == "DISCOVERED"


def test_concurrent_detection_requests_never_500_on_duplicate_key(api_client):
    """
    Regression test: since there is no background scheduler, the API
    layer runs detection synchronously on EVERY read -- so two
    concurrent requests for the same merchant (e.g. two widgets on one
    page loading in parallel, as the real frontend does on the
    Opportunities/Analytics pages) used to race on detection's
    check-then-insert upsert and hit the partial unique index
    (ux_opportunities_merchant_type_open) with an unhandled
    IntegrityError -> 500. A per-merchant Postgres advisory lock in
    app.modules.opportunities.detection.run_detection serializes
    concurrent runs for the same merchant; this fires many real
    concurrent HTTP requests (via a thread pool, not sequentially) and
    asserts every single one succeeds.
    """
    import concurrent.futures

    def _fetch():
        return api_client.get("/api/opportunities", params={"page_size": 5})

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(lambda _: _fetch(), range(16)))

    statuses = [r.status_code for r in responses]
    assert all(s == 200 for s in statuses), f"expected all 200s, got {statuses}"

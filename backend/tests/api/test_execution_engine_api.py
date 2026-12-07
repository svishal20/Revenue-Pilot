"""
Phase 8 execution engine tests -- ALL against real HTTP requests handled
by the real FastAPI app, backed by a real PostgreSQL test database.

Pipeline under test: opportunity (optional) -> action preview -> policy
evaluation -> ALLOW/DENY/REQUIRES_REVIEW -> execution -> action record
-> audit log.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import insert, select

from app.core.constants import DEMO_MERCHANT_ID
from app.models.customer import Customer
from app.models.enums import ExecutionMode, MarginBand
from app.models.product import Product

pytestmark = pytest.mark.db

DEMO_ID = uuid.UUID(DEMO_MERCHANT_ID)


def _real_customer(raw_session):
    return raw_session.execute(select(Customer).where(Customer.merchant_id == DEMO_ID)).scalars().first()


def _real_product(raw_session, *, inventory_gt_zero=True):
    stmt = select(Product).where(Product.merchant_id == DEMO_ID)
    stmt = stmt.where(Product.inventory > 0) if inventory_gt_zero else stmt.where(Product.inventory == 0)
    return raw_session.execute(stmt).scalars().first()


def _preview_payload(**overrides):
    payload = {"action_type": "discount_offer", "discount_percent": "5", "estimated_cost": "100"}
    payload.update(overrides)
    return payload


# --------------------------------------------------------------------
# Preview: opportunity -> action preview -> policy evaluation
# --------------------------------------------------------------------

def test_preview_persists_action_with_requires_review_by_default(api_client):
    response = api_client.post("/api/execution/preview", json=_preview_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "requires_review"
    assert body["decision"] == "requires_review"
    assert body["mode"] == "simulate"
    assert body["executed_at"] is None
    assert body["id"]


def test_preview_persists_action_with_allow_when_approval_not_required(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    response = api_client.post("/api/execution/preview", json=_preview_payload())
    body = response.json()
    assert body["status"] == "previewed"
    assert body["decision"] == "allow"


def test_preview_persists_action_with_denied_status(api_client):
    response = api_client.post(
        "/api/execution/preview", json=_preview_payload(action_type="win_back_outreach")
    )
    body = response.json()
    assert body["status"] == "denied"
    assert body["decision"] == "deny"


def test_preview_with_real_opportunity(api_client):
    """GET /api/opportunities runs the Phase 5 detection engine synchronously before reading, so
    the seeded demo merchant (real abandoned carts, at-risk customers, etc.) always has at least
    one real opportunity afterward -- no need to guess or skip."""
    opportunities = api_client.get("/api/opportunities", params={"page_size": 1}).json()
    assert opportunities["meta"]["total_items"] > 0
    opportunity_id = opportunities["items"][0]["id"]

    response = api_client.post(
        "/api/execution/preview", json=_preview_payload(opportunity_id=opportunity_id)
    )
    assert response.status_code == 200
    assert response.json()["opportunity_id"] == opportunity_id


def test_preview_rejects_live_mode_not_yet_supported(api_client):
    response = api_client.post("/api/execution/preview", json=_preview_payload(mode="live"))
    assert response.status_code == 400


# --------------------------------------------------------------------
# Execution gating: DENY cannot execute, REQUIRES_REVIEW needs approval
# --------------------------------------------------------------------

def test_execute_denied_action_returns_409(api_client):
    preview = api_client.post(
        "/api/execution/preview", json=_preview_payload(action_type="win_back_outreach")
    ).json()
    response = api_client.post("/api/execution/execute", json={"action_id": preview["id"]})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_ACTION_STATE"


def test_execute_requires_review_without_approval_returns_400(api_client):
    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    assert preview["status"] == "requires_review"
    response = api_client.post("/api/execution/execute", json={"action_id": preview["id"]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "REQUIRES_APPROVAL"


def test_execute_requires_review_with_blank_approval_still_returns_400(api_client):
    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    response = api_client.post(
        "/api/execution/execute", json={"action_id": preview["id"], "approved_by": "   "}
    )
    assert response.status_code == 422  # rejected by schema validation before it even reaches the service


def test_execute_requires_review_with_approval_executes_successfully(api_client):
    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    response = api_client.post(
        "/api/execution/execute", json={"action_id": preview["id"], "approved_by": "owner@example.com"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "executed"
    assert body["approved_by"] == "owner@example.com"
    assert body["approved_at"] is not None
    assert body["executed_at"] is not None


def test_execute_allow_action_executes_without_approval(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    assert preview["status"] == "previewed"
    response = api_client.post("/api/execution/execute", json={"action_id": preview["id"]})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "executed"
    assert body["approved_by"] is None


def test_execute_nonexistent_action_is_404(api_client):
    response = api_client.post("/api/execution/execute", json={"action_id": str(uuid.uuid4())})
    assert response.status_code == 404


# --------------------------------------------------------------------
# Policy is rechecked immediately before execution
# --------------------------------------------------------------------

def test_policy_is_rechecked_immediately_before_execution(demo_policy, api_client):
    """
    Preview while approval is not required and the budget is generous
    (-> ALLOW/PREVIEWED). Then, BEFORE calling execute, tighten the
    daily budget below the action's own estimated_cost. The execute
    call must re-evaluate against the NEW policy and deny -- proving
    the recheck genuinely re-reads current policy state rather than
    reusing the decision cached at preview time.
    """
    policy, session = demo_policy
    policy.approval_required = False
    policy.daily_budget = Decimal("10000.00")
    session.commit()

    preview = api_client.post(
        "/api/execution/preview", json=_preview_payload(estimated_cost="500")
    ).json()
    assert preview["status"] == "previewed"
    assert preview["decision"] == "allow"

    policy.daily_budget = Decimal("100.00")
    session.commit()

    response = api_client.post("/api/execution/execute", json={"action_id": preview["id"]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "POLICY_VIOLATION"

    # The action record itself reflects the recheck's denial, not the stale preview decision.
    get_response = api_client.get(f"/api/execution/actions/{preview['id']}")
    assert get_response.json()["status"] == "denied"
    assert get_response.json()["decision"] == "deny"


def test_policy_recheck_can_newly_require_approval(demo_policy, api_client):
    """An action previewed while approval_required=False, then the merchant flips
    approval_required=True before execute -- execute must now demand approval."""
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    assert preview["status"] == "previewed"

    policy.approval_required = True
    session.commit()

    response = api_client.post("/api/execution/execute", json={"action_id": preview["id"]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "REQUIRES_APPROVAL"


# --------------------------------------------------------------------
# Idempotency and duplicate requests
# --------------------------------------------------------------------

def test_execute_is_idempotent_on_retry(api_client):
    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    first = api_client.post(
        "/api/execution/execute", json={"action_id": preview["id"], "approved_by": "owner"}
    ).json()
    assert first["status"] == "executed"

    second = api_client.post(
        "/api/execution/execute", json={"action_id": preview["id"], "approved_by": "someone-else"}
    ).json()
    assert second["status"] == "executed"
    assert second["executed_at"] == first["executed_at"]
    # The second call's different approver must NOT overwrite who actually approved it.
    assert second["approved_by"] == "owner"


def test_preview_idempotency_key_returns_same_action_on_retry(api_client):
    key = f"test-idem-{uuid.uuid4()}"
    first = api_client.post("/api/execution/preview", json=_preview_payload(idempotency_key=key)).json()
    second = api_client.post(
        "/api/execution/preview", json=_preview_payload(idempotency_key=key, discount_percent="9")
    ).json()
    assert first["id"] == second["id"]
    # The second call's different discount_percent must NOT have overwritten the original preview.
    assert second["discount_percent"] == first["discount_percent"]


def test_duplicate_preview_requests_without_key_create_independent_actions(api_client):
    """Without an idempotency_key, retried previews are independent -- there is no accidental
    hidden deduplication that would surprise a caller who didn't ask for it."""
    first = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    second = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    assert first["id"] != second["id"]


# --------------------------------------------------------------------
# Failed execution
# --------------------------------------------------------------------

def test_execute_fails_when_product_inventory_is_zero(demo_policy, api_client, raw_session):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    zero_inventory_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    raw_session.execute(insert(Product.__table__), [{
        "id": zero_inventory_id, "merchant_id": DEMO_ID, "name": "Zero Stock Test Widget",
        "category": "Test", "price": Decimal("999.00"), "inventory": 0, "margin_band": MarginBand.MEDIUM,
        "is_active": True, "created_at": now, "updated_at": now,
    }])
    raw_session.commit()

    preview = api_client.post(
        "/api/execution/preview", json=_preview_payload(product_id=str(zero_inventory_id))
    ).json()
    assert preview["status"] == "previewed"

    response = api_client.post("/api/execution/execute", json={"action_id": preview["id"]})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "failed"
    assert "inventory" in body["failure_reason"].lower()
    assert body["executed_at"] is None


def test_failed_execution_is_not_retried_as_executed(demo_policy, api_client, raw_session):
    """Once FAILED, calling execute again must not be silently treated as already-EXECUTED
    (only EXECUTED short-circuits) -- it is a terminal, non-executable state."""
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    zero_inventory_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    raw_session.execute(insert(Product.__table__), [{
        "id": zero_inventory_id, "merchant_id": DEMO_ID, "name": "Zero Stock Retry Widget",
        "category": "Test", "price": Decimal("999.00"), "inventory": 0, "margin_band": MarginBand.MEDIUM,
        "is_active": True, "created_at": now, "updated_at": now,
    }])
    raw_session.commit()

    preview = api_client.post(
        "/api/execution/preview", json=_preview_payload(product_id=str(zero_inventory_id))
    ).json()
    first = api_client.post("/api/execution/execute", json={"action_id": preview["id"]}).json()
    assert first["status"] == "failed"

    second = api_client.post("/api/execution/execute", json={"action_id": preview["id"]})
    assert second.status_code == 409


# --------------------------------------------------------------------
# SIMULATE mode
# --------------------------------------------------------------------

def test_execute_live_mode_action_is_rejected(api_client, raw_session):
    """A LIVE-mode action can't even be previewed today (see test_preview_rejects_live_mode_not_yet_supported),
    but defend in depth: an action manually forced into LIVE mode at the DB level must also be
    rejected at execute time, never silently treated as SIMULATE."""
    from sqlalchemy import update

    from app.models.action import Action

    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    raw_session.execute(
        update(Action.__table__).where(Action.__table__.c.id == uuid.UUID(preview["id"])).values(mode=ExecutionMode.LIVE)
    )
    raw_session.commit()

    response = api_client.post(
        "/api/execution/execute", json={"action_id": preview["id"], "approved_by": "owner"}
    )
    assert response.status_code == 400


# --------------------------------------------------------------------
# Audit logging
# --------------------------------------------------------------------

def test_preview_and_execute_write_audit_log_entries(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    api_client.post("/api/execution/execute", json={"action_id": preview["id"]})

    logs = api_client.get(
        "/api/audit-logs", params={"entity_type": "action", "page_size": 100}
    ).json()["items"]
    matching = [log for log in logs if log["entity_id"] == preview["id"]]
    event_types = {log["event_type"] for log in matching}
    assert "action_previewed" in event_types
    assert "action_executed" in event_types


def test_denied_execution_recheck_writes_audit_log(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    policy.daily_budget = Decimal("10000.00")
    session.commit()

    preview = api_client.post(
        "/api/execution/preview", json=_preview_payload(estimated_cost="500")
    ).json()
    policy.daily_budget = Decimal("100.00")
    session.commit()
    api_client.post("/api/execution/execute", json={"action_id": preview["id"]})

    logs = api_client.get(
        "/api/audit-logs", params={"entity_type": "action", "page_size": 100}
    ).json()["items"]
    matching = [log for log in logs if log["entity_id"] == preview["id"]]
    event_types = {log["event_type"] for log in matching}
    assert "execution_denied_on_recheck" in event_types


# --------------------------------------------------------------------
# GET /api/execution/actions, /api/execution/actions/{id}
# --------------------------------------------------------------------

def test_list_actions_filters_by_status(api_client):
    api_client.post("/api/execution/preview", json=_preview_payload(action_type="win_back_outreach"))
    response = api_client.get("/api/execution/actions", params={"status": "denied", "page_size": 100})
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["total_items"] >= 1
    assert all(item["status"] == "denied" for item in body["items"])


def test_get_action_by_id(api_client):
    preview = api_client.post("/api/execution/preview", json=_preview_payload()).json()
    response = api_client.get(f"/api/execution/actions/{preview['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == preview["id"]


def test_get_action_404_for_random_id(api_client):
    response = api_client.get(f"/api/execution/actions/{uuid.uuid4()}")
    assert response.status_code == 404


# --------------------------------------------------------------------
# Merchant isolation
# --------------------------------------------------------------------

def test_preview_rejects_other_merchants_customer(api_client, merchant_b):
    response = api_client.post(
        "/api/execution/preview", json=_preview_payload(customer_id=str(merchant_b["customer_id"]))
    )
    assert response.status_code == 400


def test_cannot_get_merchant_b_action_by_id(api_client, merchant_b):
    response = api_client.get(f"/api/execution/actions/{merchant_b['action_id']}")
    assert response.status_code == 404


def test_cannot_execute_merchant_b_action(api_client, merchant_b):
    response = api_client.post("/api/execution/execute", json={"action_id": str(merchant_b["action_id"])})
    assert response.status_code == 404


def test_merchant_b_action_not_in_merchant_a_action_list(api_client, merchant_b):
    response = api_client.get("/api/execution/actions", params={"page_size": 100})
    ids = [item["id"] for item in response.json()["items"]]
    assert str(merchant_b["action_id"]) not in ids


def test_merchant_a_daily_budget_unaffected_by_merchant_b_spend(api_client, merchant_b, demo_policy, raw_session):
    """
    Merchant B's real EXECUTED action (see conftest.merchant_b, estimated_cost=100) must never
    count toward Merchant A's daily/monthly budget aggregates. Rather than assuming Merchant A's
    same-day spend is zero (other tests in this session may have legitimately executed real
    actions today), this computes Merchant A's ACTUAL current spend directly from the database
    first, then gives just enough headroom that a leak of Merchant B's 100 (but not a same-merchant
    request under budget) would flip the decision.
    """
    from sqlalchemy import func

    from app.models.action import Action
    from app.models.enums import ActionExecutionStatus

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    actual_merchant_a_spend_today = raw_session.execute(
        select(func.coalesce(func.sum(Action.estimated_cost), 0)).where(
            Action.merchant_id == DEMO_ID,
            Action.status == ActionExecutionStatus.EXECUTED,
            Action.created_at >= today_start,
        )
    ).scalar_one()

    policy, session = demo_policy
    policy.approval_required = False
    policy.daily_budget = actual_merchant_a_spend_today + Decimal("60.00")
    session.commit()

    response = api_client.post("/api/policies/simulate", json=_preview_payload(estimated_cost="50"))
    body = response.json()
    # If Merchant B's 100 had leaked into the aggregate, projected spend would be
    # actual_merchant_a_spend_today + 100 + 50, which exceeds the +60 headroom budget -> deny.
    # With correct isolation, it's actual_merchant_a_spend_today + 50 <= +60 headroom -> allow.
    assert body["decision"] == "allow", body["reasons"]

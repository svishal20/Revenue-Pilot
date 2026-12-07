"""
Fixtures for API tests: a FastAPI TestClient wired to the migrated +
seeded TEST_DATABASE_URL (never the dev database), plus a second
"Merchant B" created directly in that test database so isolation tests
have something real to attempt to leak.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select
from sqlalchemy.orm import sessionmaker

from app.core.constants import DEMO_MERCHANT_ID
from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.db.session import get_db
from app.main import app
from app.models.action import Action
from app.models.agent import AgentAction, AgentSession, AgentToolCall
from app.models.audit import AuditLog
from app.models.campaign import Campaign, CampaignTarget, Offer
from app.models.customer import Customer
from app.models.enums import (
    ActionExecutionStatus, ActionStatus, ActorType, CampaignStatus, CampaignTargetStatus,
    CampaignType, CustomerSegment, DiscountType, ExecutionMode, MarginBand, OpportunityType,
    OrderStatus, PaymentStatus, PolicyActionType, PolicyDecision, RiskLevel, ToolCallStatus, UserRole,
)
from app.models.merchant import Merchant, User
from app.models.opportunity import Opportunity
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.policy import Policy
from app.models.product import Product

MERCHANT_B_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
USER_B_ID = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
CUSTOMER_B_ID = uuid.UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
PRODUCT_B_ID = uuid.UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")
ORDER_B_ID = uuid.UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")
PAYMENT_B_ID = uuid.UUID("11111111-2222-3333-4444-555555555555")
CAMPAIGN_B_ID = uuid.UUID("22222222-3333-4444-5555-666666666666")
OFFER_B_ID = uuid.UUID("33333333-4444-5555-6666-777777777777")
POLICY_B_ID = uuid.UUID("44444444-5555-6666-7777-888888888888")
OPPORTUNITY_B_ID = uuid.UUID("55555555-6666-7777-8888-999999999999")
AGENT_SESSION_B_ID = uuid.UUID("66666666-7777-8888-9999-aaaaaaaaaaaa")
AGENT_ACTION_B_ID = uuid.UUID("77777777-8888-9999-aaaa-bbbbbbbbbbbb")
AGENT_TOOL_CALL_B_ID = uuid.UUID("88888888-9999-aaaa-bbbb-cccccccccccc")
AUDIT_LOG_B_ID = uuid.UUID("99999999-aaaa-bbbb-cccc-dddddddddddd")
ACTION_B_ID = uuid.UUID("aaaaaaaa-1111-2222-3333-444444444444")


@pytest.fixture(scope="session")
def merchant_b(seeded_test_db):
    """Creates a second, fully independent merchant (with one row in
    nearly every table) directly in the seeded test database, for
    isolation tests to attempt to leak data from."""
    engine = seeded_test_db
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = Session()
    now = datetime.now(timezone.utc)

    session.execute(Merchant.__table__.delete().where(Merchant.__table__.c.id == MERCHANT_B_ID))
    session.commit()

    session.execute(insert(Merchant.__table__), [{
        "id": MERCHANT_B_ID, "business_name": "Merchant B Isolation Test Co",
        "industry": "Test", "created_at": now, "updated_at": now,
    }])
    session.execute(insert(User.__table__), [{
        "id": USER_B_ID, "merchant_id": MERCHANT_B_ID, "email": "userb@merchantb-test.example.com",
        "password_hash": "not-a-real-hash", "role": UserRole.MERCHANT_ADMIN,
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Customer.__table__), [{
        "id": CUSTOMER_B_ID, "merchant_id": MERCHANT_B_ID, "name": "Merchant B Customer",
        "email": "customerb@example.com", "phone": None, "first_order_at": now, "last_order_at": now,
        "lifetime_value": Decimal("500.00"), "segment": CustomerSegment.ACTIVE,
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Product.__table__), [{
        "id": PRODUCT_B_ID, "merchant_id": MERCHANT_B_ID, "name": "Merchant B Product",
        "category": "Test", "price": Decimal("500.00"), "inventory": 10,
        "margin_band": MarginBand.MEDIUM, "is_active": True, "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Order.__table__), [{
        "id": ORDER_B_ID, "merchant_id": MERCHANT_B_ID, "customer_id": CUSTOMER_B_ID,
        "status": OrderStatus.PAID, "subtotal": Decimal("500.00"), "discount_amount": Decimal("0.00"),
        "shipping_amount": Decimal("0.00"), "tax_amount": Decimal("25.00"), "total": Decimal("525.00"),
        "currency": "INR", "completed_at": now, "created_at": now, "updated_at": now,
    }])
    session.execute(insert(OrderItem.__table__), [{
        "id": uuid.uuid4(), "order_id": ORDER_B_ID, "product_id": PRODUCT_B_ID,
        "quantity": 1, "unit_price": Decimal("500.00"), "line_total": Decimal("500.00"),
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Payment.__table__), [{
        "id": PAYMENT_B_ID, "order_id": ORDER_B_ID, "merchant_id": MERCHANT_B_ID,
        "razorpay_order_id": None, "razorpay_payment_id": None, "razorpay_payment_link_id": None,
        "status": PaymentStatus.CAPTURED, "amount": Decimal("525.00"),
        "idempotency_key": f"api-test-{PAYMENT_B_ID}", "raw_webhook_ref": None,
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Policy.__table__), [{
        "id": POLICY_B_ID, "merchant_id": MERCHANT_B_ID, "max_discount_percent": Decimal("15.00"),
        "max_campaign_budget": Decimal("5000.00"), "max_transaction_amount": Decimal("10000.00"),
        "approval_required": True, "allowed_actions": [], "blocked_actions": [],
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Campaign.__table__), [{
        "id": CAMPAIGN_B_ID, "merchant_id": MERCHANT_B_ID, "opportunity_id": None,
        "name": "Merchant B Campaign", "type": CampaignType.GENERIC, "budget": Decimal("1000.00"),
        "discount_percent": Decimal("5.00"), "status": CampaignStatus.ACTIVE,
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(CampaignTarget.__table__), [{
        "id": uuid.uuid4(), "campaign_id": CAMPAIGN_B_ID, "customer_id": CUSTOMER_B_ID,
        "status": CampaignTargetStatus.PENDING, "converted_order_id": None,
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Offer.__table__), [{
        "id": OFFER_B_ID, "merchant_id": MERCHANT_B_ID, "campaign_id": CAMPAIGN_B_ID,
        "code": "MERCHANTB10", "discount_type": DiscountType.PERCENTAGE, "discount_value": Decimal("10.00"),
        "max_uses": 100, "times_used": 0, "expires_at": now, "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Opportunity.__table__), [{
        "id": OPPORTUNITY_B_ID, "merchant_id": MERCHANT_B_ID, "type": OpportunityType.ABANDONED_CART,
        "title": "Merchant B Opportunity", "affected_customer_ids": [], "affected_product_ids": [],
        "estimated_revenue": Decimal("100.00"), "estimated_cost": Decimal("10.00"),
        "estimated_roi": Decimal("9.00"), "confidence": Decimal("0.800"), "reasoning": "test",
        "recommended_action": {}, "risk_level": RiskLevel.LOW, "status": ActionStatus.DISCOVERED,
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(AgentSession.__table__), [{
        "id": AGENT_SESSION_B_ID, "merchant_id": MERCHANT_B_ID, "user_id": USER_B_ID,
        "started_at": now, "ended_at": None, "created_at": now, "updated_at": now,
    }])
    session.execute(insert(AgentAction.__table__), [{
        "id": AGENT_ACTION_B_ID, "session_id": AGENT_SESSION_B_ID, "opportunity_id": None,
        "action_type": "test_action", "status": ActionStatus.DISCOVERED, "payload": {},
        "created_at": now, "updated_at": now,
    }])
    session.execute(insert(AgentToolCall.__table__), [{
        "id": AGENT_TOOL_CALL_B_ID, "agent_action_id": AGENT_ACTION_B_ID, "session_id": AGENT_SESSION_B_ID,
        "tool_name": "test_tool", "arguments": {}, "result": {}, "status": ToolCallStatus.SUCCESS,
        "latency_ms": 10, "created_at": now, "updated_at": now,
    }])
    session.execute(insert(AuditLog.__table__), [{
        "id": AUDIT_LOG_B_ID, "merchant_id": MERCHANT_B_ID, "actor_type": ActorType.SYSTEM,
        "actor_id": None, "event_type": "test_event", "entity_type": "test", "entity_id": None,
        "request_id": None, "metadata": {}, "created_at": now, "updated_at": now,
    }])
    session.execute(insert(Action.__table__), [{
        "id": ACTION_B_ID, "merchant_id": MERCHANT_B_ID, "customer_id": CUSTOMER_B_ID,
        "product_id": PRODUCT_B_ID, "opportunity_id": None, "policy_id": POLICY_B_ID,
        "action_type": PolicyActionType.DISCOUNT_OFFER, "mode": ExecutionMode.SIMULATE,
        "status": ActionExecutionStatus.EXECUTED, "discount_percent": Decimal("5.00"),
        "discount_amount": Decimal("0.00"), "estimated_cost": Decimal("100.00"), "margin_percent": None,
        "decision": PolicyDecision.ALLOW, "decision_reasons": ["Action satisfies all policy guardrails."],
        "policy_snapshot": {}, "idempotency_key": None, "approved_by": None, "approved_at": None,
        "executed_at": now, "failure_reason": None, "created_at": now, "updated_at": now,
    }])
    session.commit()
    session.close()

    yield {
        "merchant_id": MERCHANT_B_ID, "customer_id": CUSTOMER_B_ID, "product_id": PRODUCT_B_ID,
        "order_id": ORDER_B_ID, "payment_id": PAYMENT_B_ID, "campaign_id": CAMPAIGN_B_ID,
        "offer_id": OFFER_B_ID, "policy_id": POLICY_B_ID, "opportunity_id": OPPORTUNITY_B_ID,
        "agent_session_id": AGENT_SESSION_B_ID, "agent_action_id": AGENT_ACTION_B_ID,
        "agent_tool_call_id": AGENT_TOOL_CALL_B_ID, "audit_log_id": AUDIT_LOG_B_ID,
        "action_id": ACTION_B_ID,
    }


@pytest.fixture()
def raw_session(seeded_test_db):
    """
    A plain SQLAlchemy session bound to the seeded test database, for
    tests that need to set up or inspect rows directly (e.g. inserting
    a backdated EXECUTED Action to test cooldown/outreach guardrails,
    or temporarily tweaking a policy's guardrail values) rather than
    through the HTTP API. Always closed at teardown; does NOT auto-roll
    back -- tests that mutate shared rows (like the one demo policy)
    must restore them explicitly.
    """
    engine = seeded_test_db
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def demo_policy(raw_session):
    """
    Yields the demo merchant's real Policy row for tests that need to
    temporarily change a guardrail value (e.g. allowed_segments) to
    exercise a rule -- automatically restored to its original values
    (whatever the seed script set) after the test, so no test leaks
    policy state into any other test.
    """
    from app.models.policy import Policy

    policy = raw_session.execute(
        select(Policy).where(Policy.merchant_id == uuid.UUID(DEMO_MERCHANT_ID))
    ).scalar_one()
    original = {c.name: getattr(policy, c.name) for c in Policy.__table__.columns if c.name != "id"}
    try:
        yield policy, raw_session
    finally:
        for key, value in original.items():
            setattr(policy, key, value)
        raw_session.commit()


@pytest.fixture()
def api_client(seeded_test_db, merchant_b):
    """
    A TestClient wired to the seeded test database, authenticated (via
    dependency override) as the DEMO merchant (Merchant A) -- exactly
    the identity every real request in this phase resolves to.
    """
    engine = seeded_test_db
    TestSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_current_merchant():
        return CurrentMerchant(id=uuid.UUID(DEMO_MERCHANT_ID), business_name="Aarambh Lifestyle")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_merchant] = override_get_current_merchant
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_merchant, None)

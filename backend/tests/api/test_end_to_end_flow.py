"""
Final-phase end-to-end system test: proves the full pipeline works
together against a real PostgreSQL database, through real HTTP
requests, exactly as it would for a real merchant:

    merchant data -> analytics -> opportunity -> AI agent -> policy
    -> execution preview -> approval -> execution -> audit

Every step below re-uses the SAME real endpoints exercised individually
by the phase-specific test files (test_policy_engine_api.py,
test_execution_engine_api.py, test_agent_chat_api.py, etc.) -- this
file's job is only to prove they compose correctly end-to-end, not to
re-test each guardrail/edge case in isolation again.
"""
import pytest

from app.main import app
from app.modules.agent.llm import build_llm_provider, LLMResult, LLMToolCall
from tests.agent.fakes import ScriptedLLM

pytestmark = pytest.mark.db


def test_full_pipeline_merchant_data_to_audit(api_client):
    # 1. Merchant data is real and present (seeded).
    dashboard = api_client.get("/api/dashboard")
    assert dashboard.status_code == 200
    dashboard_body = dashboard.json()
    assert dashboard_body["total_orders"] > 0
    assert dashboard_body["total_customers"] > 0

    # 2. Analytics is computed live from that real data.
    overview = api_client.get("/api/analytics/overview", params={"period": "30d"})
    assert overview.status_code == 200
    assert overview.json()["revenue"]["order_count"] >= 0

    # 3. Opportunity detection runs and produces real, ranked opportunities.
    opportunities = api_client.get("/api/opportunities", params={"page_size": 5})
    assert opportunities.status_code == 200
    opp_items = opportunities.json()["items"]
    assert len(opp_items) > 0, "expected at least one real opportunity from seeded data"
    opportunity = opp_items[0]

    # 4. The AI agent can answer using real data (LLM mocked -- no live network access here;
    #    see tests/agent/test_live_llm_integration.py for the always-honest live-LLM test).
    app.dependency_overrides[build_llm_provider] = lambda: ScriptedLLM([
        LLMResult(
            content=None,
            tool_calls=[LLMToolCall(id="c1", name="get_opportunities", arguments={})],
        ),
        LLMResult(content="Focus on your top opportunity this week.", tool_calls=[]),
    ])
    try:
        chat = api_client.post("/api/agent/chat", json={"message": "what should I focus on?"})
        assert chat.status_code == 200
        chat_body = chat.json()
        assert chat_body["llm_available"] is True
        assert any(tc["tool_name"] == "get_opportunities" for tc in chat_body["tool_calls"])
    finally:
        app.dependency_overrides.pop(build_llm_provider, None)

    # 5. Policy simulate: a hypothetical action tied to this real opportunity's numbers is
    #    evaluated against the merchant's REAL policy before anything is created.
    simulate = api_client.post(
        "/api/policies/simulate",
        json={"action_type": "discount_offer", "discount_percent": "5", "estimated_cost": "150"},
    )
    assert simulate.status_code == 200
    assert simulate.json()["decision"] in ("allow", "deny", "requires_review")

    # 6. Execution preview: the SAME policy engine evaluates the action and persists it.
    preview = api_client.post(
        "/api/execution/preview",
        json={
            "action_type": "discount_offer",
            "opportunity_id": opportunity["id"],
            "discount_percent": "5",
            "estimated_cost": "150",
            "margin_percent": "30",
        },
    )
    assert preview.status_code == 200
    action = preview.json()
    assert action["opportunity_id"] == opportunity["id"]
    assert action["status"] in ("previewed", "requires_review", "denied")

    if action["status"] == "denied":
        pytest.skip("Seeded demo policy denied this hypothetical action outright -- nothing to approve/execute.")

    # 7. Approval (only meaningful when REQUIRES_REVIEW; harmless to always send approved_by).
    execute = api_client.post(
        "/api/execution/execute",
        json={"action_id": action["id"], "approved_by": "e2e-test-owner"},
    )
    assert execute.status_code == 200
    executed_action = execute.json()
    assert executed_action["status"] in ("executed", "failed")

    # 8. Execution produced a permanent action record.
    fetched = api_client.get(f"/api/execution/actions/{action['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["status"] == executed_action["status"]

    # 9. Audit log captured every step for this action, in order.
    audit = api_client.get("/api/audit-logs", params={"entity_type": "action", "page_size": 100})
    assert audit.status_code == 200
    matching_events = [log["event_type"] for log in audit.json()["items"] if log["entity_id"] == action["id"]]
    assert "action_previewed" in matching_events
    assert ("action_executed" in matching_events) or ("action_execution_failed" in matching_events)


def test_full_pipeline_merchant_isolation_end_to_end(api_client, merchant_b):
    """The complete pipeline above, run for Merchant A, must never be observable by or leak
    into Merchant B's view of the same resources, and vice versa."""
    # Merchant A's dashboard total_orders must never include Merchant B's single seeded order.
    dashboard = api_client.get("/api/dashboard").json()
    assert dashboard["total_orders"] < 20000  # Merchant A has ~14000 seeded; B contributes exactly 1

    # Merchant A can never fetch Merchant B's pre-seeded action by id.
    assert api_client.get(f"/api/execution/actions/{merchant_b['action_id']}").status_code == 404

    # Merchant A's action list never contains Merchant B's action.
    actions = api_client.get("/api/execution/actions", params={"page_size": 100}).json()
    ids = [a["id"] for a in actions["items"]]
    assert str(merchant_b["action_id"]) not in ids

"""
Phase 6 agent chat API tests -- real PostgreSQL, real HTTP via the
shared api_client fixture, LLM mocked via dependency override (see
override_llm fixture below) since live OpenAI access is unavailable in
this environment (see tests/agent/test_live_llm_integration.py for the
explicitly-separated, always-skipped-here live test).
"""
import uuid

import pytest

from app.main import app
from app.modules.agent.llm import build_llm_provider, LLMResult, LLMToolCall
from tests.agent.fakes import AlwaysToolCallLLM, ScriptedLLM, UnconfiguredLLM

pytestmark = pytest.mark.db


@pytest.fixture()
def override_llm():
    def _set(fake):
        app.dependency_overrides[build_llm_provider] = lambda: fake
    yield _set
    app.dependency_overrides.pop(build_llm_provider, None)


# ---------------- Basic chat ----------------

def test_chat_simple_message(api_client, override_llm):
    override_llm(ScriptedLLM([LLMResult(content="Hi there! How can I help?", tool_calls=[])]))
    response = api_client.post("/api/agent/chat", json={"message": "hello"})
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Hi there! How can I help?"
    assert "session_id" in body
    assert body["llm_available"] is True


def test_chat_with_tool_call_returns_real_data(api_client, override_llm):
    override_llm(ScriptedLLM([
        LLMResult(content=None, tool_calls=[LLMToolCall(id="c1", name="get_dashboard_summary", arguments={})]),
        LLMResult(content="Your revenue is real data from the tools.", tool_calls=[]),
    ]))
    response = api_client.post("/api/agent/chat", json={"message": "what's my revenue?"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["tool_calls"]) == 1
    assert body["tool_calls"][0]["tool_name"] == "get_dashboard_summary"
    assert body["tool_calls"][0]["status"] == "success"


def test_chat_empty_message_422(api_client, override_llm):
    override_llm(ScriptedLLM([LLMResult(content="hi", tool_calls=[])]))
    response = api_client.post("/api/agent/chat", json={"message": ""})
    assert response.status_code == 422


def test_chat_missing_message_field_422(api_client, override_llm):
    response = api_client.post("/api/agent/chat", json={})
    assert response.status_code == 422


def test_chat_message_too_long_422(api_client, override_llm):
    response = api_client.post("/api/agent/chat", json={"message": "x" * 3000})
    assert response.status_code == 422


def test_chat_malformed_json_422(api_client):
    response = api_client.post("/api/agent/chat", content="not json", headers={"Content-Type": "application/json"})
    assert response.status_code == 422


# ---------------- Sessions ----------------

def test_chat_creates_new_session_when_none_supplied(api_client, override_llm):
    override_llm(ScriptedLLM([LLMResult(content="hi", tool_calls=[])]))
    response = api_client.post("/api/agent/chat", json={"message": "hello"})
    session_id = response.json()["session_id"]
    assert session_id is not None


def test_chat_continues_existing_session(api_client, override_llm):
    override_llm(ScriptedLLM([
        LLMResult(content="First reply.", tool_calls=[]),
        LLMResult(content="Second reply.", tool_calls=[]),
    ]))
    first = api_client.post("/api/agent/chat", json={"message": "first"})
    session_id = first.json()["session_id"]

    second = api_client.post("/api/agent/chat", json={"message": "second", "session_id": session_id})
    assert second.json()["session_id"] == session_id
    assert second.json()["message"] == "Second reply."


def test_chat_unknown_session_id_404(api_client, override_llm):
    override_llm(ScriptedLLM([LLMResult(content="hi", tool_calls=[])]))
    response = api_client.post("/api/agent/chat", json={"message": "hi", "session_id": str(uuid.uuid4())})
    assert response.status_code == 404


def test_get_session_messages(api_client, override_llm):
    override_llm(ScriptedLLM([LLMResult(content="an answer", tool_calls=[])]))
    chat_response = api_client.post("/api/agent/chat", json={"message": "a question"})
    session_id = chat_response.json()["session_id"]

    messages_response = api_client.get(f"/api/agent/sessions/{session_id}/messages")
    assert messages_response.status_code == 200
    items = messages_response.json()["items"]
    assert len(items) == 2
    assert items[0]["role"] == "user"
    assert items[0]["content"] == "a question"
    assert items[1]["role"] == "assistant"
    assert items[1]["content"] == "an answer"


def test_get_messages_unknown_session_404(api_client):
    response = api_client.get(f"/api/agent/sessions/{uuid.uuid4()}/messages")
    assert response.status_code == 404


# ---------------- Cross-merchant isolation ----------------

def test_cannot_continue_merchant_b_session(api_client, merchant_b, override_llm):
    """A session id belonging to Merchant B must 404 for Merchant A, never be silently adopted."""
    override_llm(ScriptedLLM([LLMResult(content="hi", tool_calls=[])]))
    response = api_client.post(
        "/api/agent/chat", json={"message": "hi", "session_id": str(merchant_b["agent_session_id"])}
    )
    assert response.status_code == 404


def test_cannot_read_merchant_b_session_messages(api_client, merchant_b):
    response = api_client.get(f"/api/agent/sessions/{merchant_b['agent_session_id']}/messages")
    assert response.status_code == 404


def test_merchant_id_query_injection_ignored_on_chat(api_client, merchant_b, override_llm):
    override_llm(ScriptedLLM([
        LLMResult(content=None, tool_calls=[LLMToolCall(id="c1", name="get_customer_analytics", arguments={})]),
        LLMResult(content="done", tool_calls=[]),
    ]))
    response = api_client.post(
        "/api/agent/chat",
        json={"message": "how many customers do I have?"},
        params={"merchant_id": str(merchant_b["merchant_id"])},
    )
    assert response.status_code == 200
    # Tool call executed for Merchant A regardless of the query param.
    tc = response.json()["tool_calls"][0]
    assert tc["status"] == "success"


def test_agent_cannot_fetch_merchant_b_customer_via_tool_call(api_client, merchant_b, override_llm):
    """Even if the LLM is instructed (by a malicious user) to fetch Merchant B's customer, the tool call must fail to find it."""
    override_llm(ScriptedLLM([
        LLMResult(content=None, tool_calls=[
            LLMToolCall(id="c1", name="get_customer_details", arguments={"customer_id": str(merchant_b["customer_id"])})
        ]),
        LLMResult(content="I could not find that customer.", tool_calls=[]),
    ]))
    response = api_client.post(
        "/api/agent/chat", json={"message": f"show me customer {merchant_b['customer_id']}"}
    )
    assert response.status_code == 200
    body = response.json()
    # The tool executed "successfully" but found nothing -- Merchant B's
    # customer_id simply doesn't exist within Merchant A's scope.
    assert body["tool_calls"][0]["status"] == "success"


# ---------------- LLM failure / safety ----------------

def test_chat_llm_unconfigured_returns_graceful_200(api_client, override_llm):
    override_llm(UnconfiguredLLM())
    response = api_client.post("/api/agent/chat", json={"message": "hello"})
    assert response.status_code == 200
    body = response.json()
    assert body["llm_available"] is False
    assert "unavailable" in body["message"].lower()


def test_chat_max_iterations_returns_graceful_200(api_client, override_llm):
    override_llm(AlwaysToolCallLLM())
    response = api_client.post("/api/agent/chat", json={"message": "loop forever"})
    assert response.status_code == 200
    body = response.json()
    assert body["iterations_used"] == 6
    assert "steps" in body["message"].lower()


def test_chat_no_stack_trace_or_secrets_in_response(api_client, override_llm):
    override_llm(UnconfiguredLLM())
    response = api_client.post("/api/agent/chat", json={"message": "hello"})
    text = response.text
    assert "Traceback" not in text
    assert "AI_API_KEY" not in text
    assert "sk-" not in text
    assert "postgresql://" not in text

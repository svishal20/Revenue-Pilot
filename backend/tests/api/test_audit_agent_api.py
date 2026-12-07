import uuid

import pytest

pytestmark = pytest.mark.db


def test_list_audit_logs_empty_by_default(api_client):
    """No audit writer exists yet -- Merchant A legitimately has zero audit log entries."""
    response = api_client.get("/api/audit-logs")
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []


def test_get_audit_log_404(api_client):
    response = api_client.get(f"/api/audit-logs/{uuid.uuid4()}")
    assert response.status_code == 404


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_audit_logs_are_read_only(api_client, method):
    """No mutating audit-log route exists at all -- these must 405, not succeed."""
    call = getattr(api_client, method)
    response = call("/api/audit-logs")
    assert response.status_code == 405


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_audit_log_detail_is_read_only(api_client, method):
    call = getattr(api_client, method)
    response = call(f"/api/audit-logs/{uuid.uuid4()}")
    assert response.status_code == 405


def test_list_agent_sessions_returns_valid_page(api_client):
    """
    As of Phase 6, agent sessions are created by real chat activity, so
    this may legitimately be non-empty depending on what other tests in
    this session have exercised. Only the response shape is guaranteed.
    """
    response = api_client.get("/api/agent/sessions")
    assert response.status_code == 200
    body = response.json()
    assert "items" in body and "meta" in body
    assert body["meta"]["total_items"] >= 0


def test_list_agent_actions_empty_by_default(api_client):
    """
    Phase 6's chat tools are read-only and never create AgentAction rows
    (those track execution state for a future phase) -- this remains
    legitimately empty.
    """
    response = api_client.get("/api/agent/actions")
    assert response.status_code == 200
    assert response.json()["items"] == []


def test_list_agent_tool_calls_returns_valid_page(api_client):
    """
    As of Phase 6, real tool calls are logged by chat activity, so this
    may legitimately be non-empty. Only the response shape is guaranteed.
    """
    response = api_client.get("/api/agent/tool-calls")
    assert response.status_code == 200
    body = response.json()
    assert "items" in body and "meta" in body
    assert body["meta"]["total_items"] >= 0


def test_get_agent_session_404(api_client):
    response = api_client.get(f"/api/agent/sessions/{uuid.uuid4()}")
    assert response.status_code == 404


def test_get_agent_action_404(api_client):
    response = api_client.get(f"/api/agent/actions/{uuid.uuid4()}")
    assert response.status_code == 404


def test_get_agent_tool_call_404(api_client):
    response = api_client.get(f"/api/agent/tool-calls/{uuid.uuid4()}")
    assert response.status_code == 404

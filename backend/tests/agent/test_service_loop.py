"""Tests for the agent orchestration loop (app/modules/agent/service.py) with mocked LLM providers."""
import uuid

import pytest

from app.modules.agent import service
from app.modules.agent.exceptions import LLMTimeoutError, LLMRateLimitError, LLMUnavailableError
from app.modules.agent.llm import LLMResult, LLMToolCall
from tests.agent.conftest import DEMO_MERCHANT_ID, DEMO_USER_ID
from tests.agent.fakes import AlwaysToolCallLLM, FailingLLM, ScriptedLLM, UnconfiguredLLM

pytestmark = pytest.mark.db


def test_simple_final_answer_no_tools(db_session):
    llm = ScriptedLLM([LLMResult(content="Hello, how can I help?", tool_calls=[])])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "hi", None, llm)
    assert result.message == "Hello, how can I help?"
    assert result.tool_calls == []
    assert result.llm_available is True
    assert result.iterations_used == 1


def test_single_tool_call_then_final_answer(db_session):
    llm = ScriptedLLM([
        LLMResult(content=None, tool_calls=[LLMToolCall(id="c1", name="get_dashboard_summary", arguments={})]),
        LLMResult(content="Your revenue is shown above.", tool_calls=[]),
    ])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "what's my revenue?", None, llm)
    assert result.iterations_used == 2
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].tool_name == "get_dashboard_summary"
    assert result.tool_calls[0].status == "success"
    assert result.message == "Your revenue is shown above."


def test_multi_step_sequential_tool_calls(db_session):
    """Two DIFFERENT tools called across two separate loop iterations -- multi-tool reasoning."""
    llm = ScriptedLLM([
        LLMResult(content=None, tool_calls=[LLMToolCall(id="c1", name="get_revenue_analytics", arguments={"period": "30d"})]),
        LLMResult(content=None, tool_calls=[LLMToolCall(id="c2", name="get_customer_analytics", arguments={"period": "30d"})]),
        LLMResult(content="Based on both revenue and customer data...", tool_calls=[]),
    ])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "give me a full picture", None, llm)
    assert result.iterations_used == 3
    assert [tc.tool_name for tc in result.tool_calls] == ["get_revenue_analytics", "get_customer_analytics"]
    assert all(tc.status == "success" for tc in result.tool_calls)


def test_multiple_tool_calls_in_single_iteration(db_session):
    """The LLM can request several tools in ONE response -- both must execute."""
    llm = ScriptedLLM([
        LLMResult(content=None, tool_calls=[
            LLMToolCall(id="c1", name="get_dashboard_summary", arguments={}),
            LLMToolCall(id="c2", name="get_abandoned_cart_summary", arguments={"period": "30d"}),
        ]),
        LLMResult(content="Here's everything.", tool_calls=[]),
    ])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "give me everything", None, llm)
    assert len(result.tool_calls) == 2
    assert {tc.tool_name for tc in result.tool_calls} == {"get_dashboard_summary", "get_abandoned_cart_summary"}


def test_unknown_tool_call_handled_gracefully(db_session):
    llm = ScriptedLLM([
        LLMResult(content=None, tool_calls=[LLMToolCall(id="c1", name="fake_tool_xyz", arguments={})]),
        LLMResult(content="I couldn't find that information.", tool_calls=[]),
    ])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "test", None, llm)
    assert result.tool_calls[0].status == "error"
    assert result.message == "I couldn't find that information."


def test_invalid_tool_arguments_handled_gracefully(db_session):
    llm = ScriptedLLM([
        LLMResult(content=None, tool_calls=[LLMToolCall(id="c1", name="get_customer_details", arguments={})]),
        LLMResult(content="I need more information to look that up.", tool_calls=[]),
    ])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "tell me about a customer", None, llm)
    assert result.tool_calls[0].status == "error"


def test_max_iterations_enforced(db_session):
    llm = AlwaysToolCallLLM()
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "loop forever", None, llm)
    assert result.iterations_used == service.MAX_TOOL_ITERATIONS
    assert "steps" in result.message.lower()
    assert len(result.tool_calls) == service.MAX_TOOL_ITERATIONS


@pytest.mark.parametrize("exc_cls", [LLMTimeoutError, LLMRateLimitError, LLMUnavailableError])
def test_llm_failure_modes_handled_gracefully(db_session, exc_cls):
    llm = FailingLLM(exc_cls("simulated failure"))
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "hello", None, llm)
    assert result.llm_available is False
    assert "unavailable" in result.message.lower()


def test_unconfigured_llm_never_calls_generate(db_session):
    llm = UnconfiguredLLM()
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "hello", None, llm)
    assert result.llm_available is False


def test_session_continuation_reuses_same_session(db_session):
    llm = ScriptedLLM([
        LLMResult(content="First answer.", tool_calls=[]),
        LLMResult(content="Second answer, building on the first.", tool_calls=[]),
    ])
    first = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "first question", None, llm)
    second = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "follow-up", first.session_id, llm)
    assert second.session_id == first.session_id
    assert second.message == "Second answer, building on the first."


def test_unknown_session_id_returns_none(db_session):
    llm = ScriptedLLM([LLMResult(content="hi", tool_calls=[])])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "hello", uuid.uuid4(), llm)
    assert result is None  # router turns this into a 404


def test_conversation_history_persisted(db_session):
    llm = ScriptedLLM([LLMResult(content="answer one", tool_calls=[])])
    result = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "question one", None, llm)
    messages = service.list_messages(db_session, DEMO_MERCHANT_ID, result.session_id)
    assert len(messages) == 2  # user turn + assistant turn
    assert messages[0].content == "question one"
    assert messages[1].content == "answer one"


def test_history_included_in_next_llm_call(db_session):
    llm = ScriptedLLM([
        LLMResult(content="I like cats.", tool_calls=[]),
        LLMResult(content="As I said, I like cats.", tool_calls=[]),
    ])
    first = service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "what do you like?", None, llm)
    service.chat(db_session, DEMO_MERCHANT_ID, DEMO_USER_ID, "what did you just say?", first.session_id, llm)

    second_call_messages = llm.calls[1]["messages"]
    contents = [m["content"] for m in second_call_messages if m["role"] in ("user", "assistant")]
    assert "what do you like?" in contents
    assert "I like cats." in contents

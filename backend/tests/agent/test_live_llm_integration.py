"""
LIVE LLM integration test -- deliberately separated from every other
Phase 6 test file (which all use mocked/fake LLM providers).

This test makes a REAL network call to OpenAI. It is SKIPPED unless
AI_API_KEY is actually set in the environment AND that key can reach
api.openai.com. In this development sandbox, outbound network access
is restricted to a fixed allow-list that does not include
api.openai.com, so this test will always skip here -- that is
correct, honest behavior, not a failure to fix. It exists so that in
an environment with real network access and a real key, this file (and
only this file) can be run to confirm actual OpenAI connectivity.

Every other Phase 6 test (tool registry, orchestration loop, chat API)
is fully deterministic and does not depend on this.
"""
import pytest

from app.core.config import get_settings
from app.modules.agent.llm import OpenAILLMProvider


def _live_llm_available() -> bool:
    settings = get_settings()
    if not settings.AI_API_KEY:
        return False
    try:
        import socket
        socket.create_connection(("api.openai.com", 443), timeout=2).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(
    not _live_llm_available(),
    reason=(
        "Live OpenAI integration test skipped: requires AI_API_KEY set AND "
        "outbound network access to api.openai.com. Neither is available in "
        "this development sandbox (egress is restricted to a fixed domain "
        "allow-list). This is a genuine environment limitation, not a faked pass."
    ),
)
def test_live_openai_chat_completion_smoke():
    settings = get_settings()
    provider = OpenAILLMProvider(api_key=settings.AI_API_KEY, model=settings.AI_MODEL)
    result = provider.generate(
        messages=[{"role": "user", "content": "Reply with exactly the word: PONG"}],
        tools=[],
    )
    assert result.content is not None
    assert "PONG" in result.content.upper()

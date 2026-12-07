"""Reusable fake LLM providers for deterministic, mocked Phase 6 tests."""
from app.modules.agent.exceptions import LLMTimeoutError, LLMUnavailableError, LLMRateLimitError
from app.modules.agent.llm import LLMProvider, LLMResult, LLMToolCall


class ScriptedLLM(LLMProvider):
    """Returns a pre-scripted sequence of LLMResults, one per call to generate()."""

    def __init__(self, script: list[LLMResult], configured: bool = True):
        self._script = list(script)
        self._configured = configured
        self.calls = []

    def is_configured(self) -> bool:
        return self._configured

    def generate(self, messages, tools) -> LLMResult:
        self.calls.append({"messages": messages, "tools": tools})
        if not self._script:
            return LLMResult(content="(no more scripted responses)", tool_calls=[])
        return self._script.pop(0)


class AlwaysToolCallLLM(LLMProvider):
    """Never produces a final answer -- used to test the max-iterations safeguard."""

    def __init__(self, tool_name: str = "get_dashboard_summary", arguments: dict | None = None):
        self.tool_name = tool_name
        self.arguments = arguments or {}

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, tools) -> LLMResult:
        return LLMResult(
            content=None,
            tool_calls=[LLMToolCall(id="loop", name=self.tool_name, arguments=self.arguments)],
        )


class UnconfiguredLLM(LLMProvider):
    def is_configured(self) -> bool:
        return False

    def generate(self, messages, tools) -> LLMResult:
        raise AssertionError("generate() should never be called when is_configured() is False")


class FailingLLM(LLMProvider):
    def __init__(self, exception: Exception):
        self._exception = exception

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, tools) -> LLMResult:
        raise self._exception

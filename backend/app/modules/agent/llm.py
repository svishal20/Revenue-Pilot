"""
LLM provider adapter -- the only module that talks to OpenAI directly.
Everything else in the agent (the tool loop, tool registry, prompts)
depends on the small `LLMProvider` interface below, not on the OpenAI
SDK, so swapping providers later means changing this file only.

API CHOICE: this uses the Chat Completions API
(`client.chat.completions.create(..., tools=..., tool_choice="auto")`)
rather than the newer Responses API. The Responses API's `client.responses`
resource is not available in the currently pinned SDK version
(openai==1.58.1) -- Chat Completions with tool calling remains fully
current and supported by OpenAI, and is the more broadly compatible
choice given the pinned dependency. See requirements.txt.
"""
import json
from dataclasses import dataclass, field

from openai import APIConnectionError, APITimeoutError, OpenAI, RateLimitError

from app.core.config import get_settings
from app.modules.agent.exceptions import LLMRateLimitError, LLMTimeoutError, LLMUnavailableError


@dataclass(frozen=True)
class LLMToolCall:
    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class LLMResult:
    content: str | None
    tool_calls: list[LLMToolCall] = field(default_factory=list)


class LLMProvider:
    """Interface every LLM provider implementation must satisfy."""

    def generate(self, messages: list[dict], tools: list[dict]) -> LLMResult:
        raise NotImplementedError

    def is_configured(self) -> bool:
        raise NotImplementedError


class OpenAILLMProvider(LLMProvider):
    def __init__(self, api_key: str, model: str, timeout_seconds: float = 30.0):
        self._api_key = api_key
        self._model = model
        self._client = OpenAI(api_key=api_key, timeout=timeout_seconds) if api_key else None

    def is_configured(self) -> bool:
        return bool(self._api_key) and self._client is not None

    def generate(self, messages: list[dict], tools: list[dict]) -> LLMResult:
        if not self.is_configured():
            raise LLMUnavailableError("AI_API_KEY is not configured.")

        openai_tools = [{"type": "function", "function": t} for t in tools]

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                tools=openai_tools or None,
                tool_choice="auto" if openai_tools else None,
            )
        except APITimeoutError as exc:
            raise LLMTimeoutError(str(exc)) from exc
        except RateLimitError as exc:
            raise LLMRateLimitError(str(exc)) from exc
        except APIConnectionError as exc:
            raise LLMUnavailableError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 -- any other SDK/API error becomes "unavailable"
            raise LLMUnavailableError(str(exc)) from exc

        choice = response.choices[0]
        message = choice.message

        tool_calls: list[LLMToolCall] = []
        if message.tool_calls:
            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments) if tc.function.arguments else {}
                except (json.JSONDecodeError, TypeError):
                    args = {}
                tool_calls.append(LLMToolCall(id=tc.id, name=tc.function.name, arguments=args))

        return LLMResult(content=message.content, tool_calls=tool_calls)


def build_llm_provider() -> LLMProvider:
    """FastAPI-dependency-friendly factory -- reads current settings each call
    so tests can monkeypatch settings without import-order issues."""
    settings = get_settings()
    return OpenAILLMProvider(api_key=settings.AI_API_KEY, model=settings.AI_MODEL)

"""
Context-management helpers: JSON-safe serialization for tool results,
bounded tool-result size, and bounded conversation history assembly --
so we never send the entire database (or unbounded history) to the LLM.
"""
import json
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

MAX_TOOL_RESULT_CHARS = 8000
MAX_LIST_ITEMS = 20
MAX_HISTORY_MESSAGES = 20  # most recent user/assistant turns kept as context


def serialize_for_llm(value):
    """Recursively converts a value tree into JSON-safe primitives --
    Decimal/UUID/datetime -> str, Enum -> .value, lists bounded to
    MAX_LIST_ITEMS so a single tool result can't balloon the prompt."""
    if isinstance(value, dict):
        return {k: serialize_for_llm(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize_for_llm(v) for v in list(value)[:MAX_LIST_ITEMS]]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return value


def bound_tool_result(result: dict) -> dict:
    """Caps the JSON size of a tool result before it's sent back to the
    LLM (and stored). Truncates rather than raising -- a big result is
    a data-shape issue, not a tool failure."""
    text = json.dumps(result, default=str)
    if len(text) <= MAX_TOOL_RESULT_CHARS:
        return result
    return {
        "truncated": True,
        "note": f"Result was too large ({len(text)} chars) and has been truncated.",
        "partial": text[:MAX_TOOL_RESULT_CHARS],
    }


def build_messages(system_prompt: str, history: list, user_message: str) -> list[dict]:
    """
    Builds the message list sent to the LLM: system prompt + the most
    recent bounded user/assistant turns + the new user message. Tool
    round-trip messages are NOT replayed from history -- they're
    ephemeral to a single chat() call's loop, not persisted across
    requests (see app/modules/agent/service.py).
    """
    messages = [{"role": "system", "content": system_prompt}]
    relevant = [m for m in history if m.role.value in ("user", "assistant")][-MAX_HISTORY_MESSAGES:]
    for m in relevant:
        messages.append({"role": m.role.value, "content": m.content})
    messages.append({"role": "user", "content": user_message})
    return messages

"""
Agent orchestration: the tool-call loop tying together the LLM
provider, the tool registry, and conversation persistence.

    user message -> LLM -> tool call(s)? -> validated tool execution
    -> tool result -> LLM -> ... -> final answer

Every step that can fail (LLM unreachable, malformed tool call, unknown
tool, tool execution error) is caught here and turned into either a
tool-result the LLM can react to, or a graceful fallback ChatResult --
this function never raises an unhandled exception for those cases and
never blocks indefinitely (MAX_TOOL_ITERATIONS bounds the loop).
"""
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.agent import AgentAction, AgentMessage, AgentSession, AgentToolCall
from app.models.enums import MessageRole, ToolCallStatus
from app.modules.agent.context import build_messages, serialize_for_llm
from app.modules.agent.exceptions import (
    InvalidToolArgumentsError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
    ToolExecutionError,
    UnknownToolError,
)
from app.modules.agent.llm import LLMProvider
from app.modules.agent.prompts import SYSTEM_PROMPT
from app.modules.agent.tool_registry import execute_tool, get_tool_specs

MAX_TOOL_ITERATIONS = 6

FALLBACK_LLM_UNAVAILABLE = (
    "The AI assistant is temporarily unavailable (no LLM connection configured or reachable). "
    "You can still view your data directly via the dashboard, analytics, and opportunities pages."
)
FALLBACK_MAX_ITERATIONS = (
    "I wasn't able to fully complete that request within my allowed number of steps. "
    "Please try a more specific question, or break it into smaller questions."
)


@dataclass
class ToolCallRecord:
    tool_name: str
    arguments: dict
    status: str
    latency_ms: int


@dataclass
class ChatResult:
    session_id: UUID
    message: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    llm_available: bool = True
    iterations_used: int = 0


def _get_or_create_session(
    db: Session, merchant_id: UUID, user_id: UUID, session_id: UUID | None
) -> AgentSession | None:
    """Returns None if session_id was supplied but doesn't belong to this
    merchant (or doesn't exist) -- the caller (router) turns that into a 404.
    A client-provided session id is ALWAYS checked against merchant_id here;
    it is never trusted at face value."""
    if session_id is not None:
        return db.execute(
            select(AgentSession).where(AgentSession.id == session_id, AgentSession.merchant_id == merchant_id)
        ).scalar_one_or_none()

    session = AgentSession(merchant_id=merchant_id, user_id=user_id, started_at=datetime.now(timezone.utc))
    db.add(session)
    db.flush()
    return session


def _persist_message(db: Session, session_id: UUID, role: MessageRole, content: str) -> None:
    db.add(AgentMessage(session_id=session_id, role=role, content=content))


def _load_history(db: Session, session_id: UUID) -> list[AgentMessage]:
    return list(
        db.execute(
            select(AgentMessage).where(AgentMessage.session_id == session_id).order_by(AgentMessage.created_at)
        ).scalars().all()
    )


def _dumps(value) -> str:
    return json.dumps(serialize_for_llm(value), default=str)


def chat(
    db: Session,
    merchant_id: UUID,
    user_id: UUID,
    user_message: str,
    session_id: UUID | None,
    llm_provider: LLMProvider,
) -> ChatResult | None:
    """Returns None if a supplied session_id doesn't belong to this merchant."""
    session = _get_or_create_session(db, merchant_id, user_id, session_id)
    if session is None:
        return None

    history = _load_history(db, session.id)
    _persist_message(db, session.id, MessageRole.USER, user_message)
    db.commit()

    if not llm_provider.is_configured():
        _persist_message(db, session.id, MessageRole.ASSISTANT, FALLBACK_LLM_UNAVAILABLE)
        db.commit()
        return ChatResult(session_id=session.id, message=FALLBACK_LLM_UNAVAILABLE, llm_available=False)

    messages = build_messages(SYSTEM_PROMPT, history, user_message)
    tool_specs = get_tool_specs()
    tool_records: list[ToolCallRecord] = []

    iterations = 0
    while iterations < MAX_TOOL_ITERATIONS:
        iterations += 1
        try:
            result = llm_provider.generate(messages, tool_specs)
        except (LLMTimeoutError, LLMRateLimitError, LLMUnavailableError):
            _persist_message(db, session.id, MessageRole.ASSISTANT, FALLBACK_LLM_UNAVAILABLE)
            db.commit()
            return ChatResult(
                session_id=session.id, message=FALLBACK_LLM_UNAVAILABLE,
                tool_calls=tool_records, llm_available=False, iterations_used=iterations,
            )

        if not result.tool_calls:
            final_text = result.content or "I don't have a response for that."
            _persist_message(db, session.id, MessageRole.ASSISTANT, final_text)
            db.commit()
            return ChatResult(
                session_id=session.id, message=final_text,
                tool_calls=tool_records, llm_available=True, iterations_used=iterations,
            )

        messages.append({
            "role": "assistant",
            "content": result.content,
            "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": _dumps(tc.arguments)}}
                for tc in result.tool_calls
            ],
        })

        for tc in result.tool_calls:
            start = time.time()
            try:
                tool_result = execute_tool(db, merchant_id, tc.name, tc.arguments)
                status = ToolCallStatus.SUCCESS
            except UnknownToolError as exc:
                tool_result, status = {"error": str(exc)}, ToolCallStatus.ERROR
            except InvalidToolArgumentsError as exc:
                tool_result, status = {"error": str(exc)}, ToolCallStatus.ERROR
            except ToolExecutionError:
                tool_result, status = {"error": "Something went wrong retrieving that data."}, ToolCallStatus.ERROR
            latency_ms = int((time.time() - start) * 1000)

            safe_arguments = serialize_for_llm(tc.arguments) if isinstance(tc.arguments, dict) else {}
            db.add(AgentToolCall(
                session_id=session.id, tool_name=tc.name, arguments=safe_arguments,
                result=tool_result, status=status, latency_ms=latency_ms,
            ))
            tool_records.append(ToolCallRecord(
                tool_name=tc.name, arguments=safe_arguments, status=status.value, latency_ms=latency_ms,
            ))
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": _dumps(tool_result)})

        db.commit()

    _persist_message(db, session.id, MessageRole.ASSISTANT, FALLBACK_MAX_ITERATIONS)
    db.commit()
    return ChatResult(
        session_id=session.id, message=FALLBACK_MAX_ITERATIONS,
        tool_calls=tool_records, llm_available=True, iterations_used=iterations,
    )


def list_messages(db: Session, merchant_id: UUID, session_id: UUID):
    """Merchant-scoped: returns None if the session doesn't belong to this merchant."""
    session = db.execute(
        select(AgentSession).where(AgentSession.id == session_id, AgentSession.merchant_id == merchant_id)
    ).scalar_one_or_none()
    if session is None:
        return None
    return _load_history(db, session_id)


# ---------------- Phase 3: read-only observability ----------------
# IMPORTANT ISOLATION NOTE: agent_actions and agent_tool_calls do not
# have their own merchant_id column -- they belong to an agent_session,
# which does. Every query here therefore JOINS through AgentSession and
# filters on AgentSession.merchant_id.

def list_agent_sessions(db: Session, merchant_id: UUID, pagination) -> tuple[list[AgentSession], int]:
    conditions = [AgentSession.merchant_id == merchant_id]
    total = db.execute(select(func.count()).select_from(AgentSession).where(*conditions)).scalar_one()
    stmt = (
        select(AgentSession)
        .where(*conditions)
        .order_by(AgentSession.started_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_agent_session(db: Session, merchant_id: UUID, session_id: UUID) -> AgentSession | None:
    stmt = select(AgentSession).where(AgentSession.merchant_id == merchant_id, AgentSession.id == session_id)
    return db.execute(stmt).scalar_one_or_none()


def list_agent_actions(db: Session, merchant_id: UUID, pagination, status=None) -> tuple[list[AgentAction], int]:
    conditions = [AgentSession.merchant_id == merchant_id]
    if status:
        conditions.append(AgentAction.status == status)

    base = select(AgentAction).join(AgentSession, AgentAction.session_id == AgentSession.id).where(*conditions)
    count_stmt = (
        select(func.count()).select_from(AgentAction)
        .join(AgentSession, AgentAction.session_id == AgentSession.id).where(*conditions)
    )
    total = db.execute(count_stmt).scalar_one()
    stmt = base.order_by(AgentAction.created_at.desc()).offset(pagination.offset).limit(pagination.page_size)
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_agent_action(db: Session, merchant_id: UUID, action_id: UUID) -> AgentAction | None:
    stmt = (
        select(AgentAction)
        .join(AgentSession, AgentAction.session_id == AgentSession.id)
        .where(AgentSession.merchant_id == merchant_id, AgentAction.id == action_id)
    )
    return db.execute(stmt).scalar_one_or_none()


def list_agent_tool_calls(db: Session, merchant_id: UUID, pagination, tool_name: str | None = None) -> tuple[list[AgentToolCall], int]:
    conditions = [AgentSession.merchant_id == merchant_id]
    if tool_name:
        conditions.append(AgentToolCall.tool_name == tool_name)

    base = (
        select(AgentToolCall)
        .join(AgentSession, AgentToolCall.session_id == AgentSession.id)
        .where(*conditions)
    )
    count_stmt = (
        select(func.count()).select_from(AgentToolCall)
        .join(AgentSession, AgentToolCall.session_id == AgentSession.id).where(*conditions)
    )
    total = db.execute(count_stmt).scalar_one()
    stmt = base.order_by(AgentToolCall.created_at.desc()).offset(pagination.offset).limit(pagination.page_size)
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_agent_tool_call(db: Session, merchant_id: UUID, tool_call_id: UUID) -> AgentToolCall | None:
    stmt = (
        select(AgentToolCall)
        .join(AgentSession, AgentToolCall.session_id == AgentSession.id)
        .where(AgentSession.merchant_id == merchant_id, AgentToolCall.id == tool_call_id)
    )
    return db.execute(stmt).scalar_one_or_none()

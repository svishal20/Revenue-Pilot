from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import ActionStatus
from app.models.merchant import User
from app.modules.agent import service
from app.modules.agent.llm import LLMProvider, build_llm_provider
from app.schemas.agent import (
    AgentActionOut,
    AgentMessageOut,
    AgentSessionOut,
    AgentToolCallOut,
    ChatRequestIn,
    ChatResponseOut,
    ToolCallSummaryOut,
)
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params

router = APIRouter(prefix="/api/agent", tags=["agent"])

# Read-only observability endpoints (sessions/actions/tool-calls) plus
# the Phase 6 conversational chat endpoint below.


def _resolve_merchant_user_id(db: Session, merchant_id: UUID) -> UUID | None:
    """
    A new agent session needs a users.id (NOT NULL FK) to attribute it
    to. There's no per-request "logged in user" yet (see demo_auth) --
    this looks up any user belonging to the current merchant, which is
    correct for both the seeded demo merchant (one user) and any test
    merchant with its own user.
    """
    return db.execute(select(User.id).where(User.merchant_id == merchant_id).limit(1)).scalar_one_or_none()


@router.post("/chat", response_model=ChatResponseOut)
def chat(
    body: ChatRequestIn,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    llm_provider: LLMProvider = Depends(build_llm_provider),
):
    """
    Conversational endpoint for the Merchant Growth Agent. A supplied
    `session_id` is always checked against the current merchant --
    another merchant's session id (or a nonexistent one) returns 404,
    never that merchant's conversation.
    """
    if body.session_id is not None:
        # Fail fast with 404 if the session doesn't belong to this merchant,
        # before doing any LLM/tool work.
        existing = service.list_messages(db, merchant.id, body.session_id)
        if existing is None:
            raise NotFoundError("Agent session not found")

    user_id = _resolve_merchant_user_id(db, merchant.id)
    if user_id is None:
        raise NotFoundError("No user found for this merchant to attribute the session to.")

    result = service.chat(
        db, merchant_id=merchant.id, user_id=user_id, user_message=body.message,
        session_id=body.session_id, llm_provider=llm_provider,
    )
    if result is None:
        raise NotFoundError("Agent session not found")

    return ChatResponseOut(
        session_id=result.session_id,
        message=result.message,
        tool_calls=[
            ToolCallSummaryOut(
                tool_name=tc.tool_name, arguments=tc.arguments, status=tc.status, latency_ms=tc.latency_ms
            )
            for tc in result.tool_calls
        ],
        llm_available=result.llm_available,
        iterations_used=result.iterations_used,
    )


@router.get("/sessions/{session_id}/messages", response_model=Page[AgentMessageOut])
def list_session_messages(
    session_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    messages = service.list_messages(db, merchant.id, session_id)
    if messages is None:
        raise NotFoundError("Agent session not found")

    total = len(messages)
    start = pagination.offset
    page_items = messages[start : start + pagination.page_size]
    return Page[AgentMessageOut](
        items=[AgentMessageOut.model_validate(m) for m in page_items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/sessions", response_model=Page[AgentSessionOut])
def list_agent_sessions(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_agent_sessions(db, merchant.id, pagination)
    return Page[AgentSessionOut](
        items=[AgentSessionOut.model_validate(s) for s in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/sessions/{session_id}", response_model=AgentSessionOut)
def get_agent_session(
    session_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    session_obj = service.get_agent_session(db, merchant.id, session_id)
    if session_obj is None:
        raise NotFoundError("Agent session not found")
    return AgentSessionOut.model_validate(session_obj)


@router.get("/actions", response_model=Page[AgentActionOut])
def list_agent_actions(
    status: ActionStatus | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_agent_actions(db, merchant.id, pagination, status=status)
    return Page[AgentActionOut](
        items=[AgentActionOut.model_validate(a) for a in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/actions/{action_id}", response_model=AgentActionOut)
def get_agent_action(
    action_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    action = service.get_agent_action(db, merchant.id, action_id)
    if action is None:
        raise NotFoundError("Agent action not found")
    return AgentActionOut.model_validate(action)


@router.get("/tool-calls", response_model=Page[AgentToolCallOut])
def list_agent_tool_calls(
    tool_name: str | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_agent_tool_calls(db, merchant.id, pagination, tool_name=tool_name)
    return Page[AgentToolCallOut](
        items=[AgentToolCallOut.model_validate(t) for t in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/tool-calls/{tool_call_id}", response_model=AgentToolCallOut)
def get_agent_tool_call(
    tool_call_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    tool_call = service.get_agent_tool_call(db, merchant.id, tool_call_id)
    if tool_call is None:
        raise NotFoundError("Agent tool call not found")
    return AgentToolCallOut.model_validate(tool_call)

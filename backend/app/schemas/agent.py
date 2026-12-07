from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ActionStatus, MessageRole, ToolCallStatus


class AgentSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    started_at: datetime
    ended_at: datetime | None


class AgentActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    opportunity_id: UUID | None
    action_type: str
    status: ActionStatus
    payload: dict
    created_at: datetime


class AgentToolCallOut(BaseModel):
    """
    Tool call arguments/results are surfaced for observability, but this
    endpoint is inherently no-secrets: no tool in this system accepts or
    returns credentials, and the agent itself never touches payment
    credentials directly (see architecture notes) -- so there is nothing
    sensitive to redact here today. Revisit if a future tool's
    arguments/result could ever carry sensitive data.
    """
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_action_id: UUID | None
    session_id: UUID
    tool_name: str
    arguments: dict
    result: dict | None
    status: ToolCallStatus
    latency_ms: int | None
    created_at: datetime


class AgentMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: MessageRole
    content: str
    created_at: datetime


class ChatRequestIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: UUID | None = None


class ToolCallSummaryOut(BaseModel):
    tool_name: str
    arguments: dict
    status: str
    latency_ms: int


class ChatResponseOut(BaseModel):
    session_id: UUID
    message: str
    tool_calls: list[ToolCallSummaryOut]
    llm_available: bool
    iterations_used: int

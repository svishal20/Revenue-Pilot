import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ActionStatus, MessageRole, ToolCallStatus
from app.models.mixins import TimestampMixin, UUIDPKMixin


class AgentSession(Base, UUIDPKMixin, TimestampMixin):
    """One conversational/agentic session between a merchant user and the agent."""
    __tablename__ = "agent_sessions"

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    merchant = relationship("Merchant")
    user = relationship("User")
    actions: Mapped[list["AgentAction"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    tool_calls: Mapped[list["AgentToolCall"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    messages: Mapped[list["AgentMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="AgentMessage.created_at"
    )


class AgentAction(Base, UUIDPKMixin, TimestampMixin):
    """
    A candidate or executing action the agent is tracking through the
    state machine defined in ActionStatus. The database — not the LLM's
    conversation history — is the source of truth for whether an action
    was actually executed.
    """
    __tablename__ = "agent_actions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[ActionStatus] = mapped_column(
        Enum(ActionStatus, name="action_status"), nullable=False, default=ActionStatus.DISCOVERED, index=True
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    session = relationship("AgentSession", back_populates="actions")


class AgentToolCall(Base, UUIDPKMixin, TimestampMixin):
    """
    Immutable record of a single tool invocation the agent made — the
    audit-critical link showing exactly which tool was called with which
    validated arguments and what the deterministic backend returned.
    """
    __tablename__ = "agent_tool_calls"
    __table_args__ = (
        CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="ck_agent_tool_calls_latency_nonneg"),
    )

    agent_action_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agent_actions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    arguments: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[ToolCallStatus] = mapped_column(Enum(ToolCallStatus, name="tool_call_status"), nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    session = relationship("AgentSession", back_populates="tool_calls")


class AgentMessage(Base, UUIDPKMixin, TimestampMixin):
    """
    A single conversation turn (Phase 6). Persisted so a session can be
    continued across requests and so one merchant can never read
    another's conversation -- every read is scoped by joining through
    agent_sessions.merchant_id, the same pattern already used for
    AgentAction/AgentToolCall.
    """
    __tablename__ = "agent_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[MessageRole] = mapped_column(Enum(MessageRole, name="message_role"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    session = relationship("AgentSession", back_populates="messages")

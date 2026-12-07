"""
Batched context loader for the Phase 7 policy engine.

Evaluating a single proposed action against a merchant's guardrails
needs a handful of aggregate facts about that merchant's REAL action
history (today's committed spend, this month's committed spend, and,
per customer + action type, the most recent EXECUTED action and how
many times that customer has already been targeted). Rather than
issuing separate ad-hoc queries every time a rule needs one of these
facts, this module runs a small, FIXED number of aggregate queries per
merchant up front and returns one immutable `PolicyContext` snapshot
that `engine.py` reads synchronously -- so evaluating one action or a
whole batch of proposed actions against the same merchant costs the
same number of round-trips to the database.

Only `ActionExecutionStatus.EXECUTED` rows count toward spend/cooldown/
outreach aggregates -- a merely PREVIEWED, DENIED, or REQUIRES_REVIEW
action never happened and must never count against the merchant's
budgets or a customer's outreach limit.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.action import Action
from app.models.enums import ActionExecutionStatus, PolicyActionType


@dataclass(frozen=True)
class PolicyContext:
    merchant_id: UUID
    as_of: datetime
    spent_today: Decimal
    spent_this_month: Decimal
    # (customer_id, action_type) -> most recent created_at among this merchant's EXECUTED actions
    last_action_at: dict[tuple[UUID, PolicyActionType], datetime] = field(default_factory=dict)
    # (customer_id, action_type) -> all-time count of this merchant's EXECUTED actions
    outreach_counts: dict[tuple[UUID, PolicyActionType], int] = field(default_factory=dict)

    def last_action_for(self, customer_id: UUID | None, action_type: PolicyActionType) -> datetime | None:
        if customer_id is None:
            return None
        return self.last_action_at.get((customer_id, action_type))

    def outreach_count_for(self, customer_id: UUID | None, action_type: PolicyActionType) -> int:
        if customer_id is None:
            return 0
        return self.outreach_counts.get((customer_id, action_type), 0)


def load_policy_context(db: Session, merchant_id: UUID, *, as_of: datetime | None = None) -> PolicyContext:
    """
    Loads everything the deterministic engine needs to evaluate ANY
    number of proposed actions for this merchant, in exactly 2 queries.
    `as_of` is injectable (rather than always `datetime.now()`) purely
    so tests can pin "today"/"this month" deterministically; production
    callers always omit it.
    """
    as_of = as_of or datetime.now(timezone.utc)
    day_start = as_of.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)

    spend_stmt = select(
        func.coalesce(
            func.sum(Action.estimated_cost).filter(Action.created_at >= day_start), 0
        ),
        func.coalesce(
            func.sum(Action.estimated_cost).filter(Action.created_at >= month_start), 0
        ),
    ).where(
        Action.merchant_id == merchant_id,
        Action.status == ActionExecutionStatus.EXECUTED,
    )
    spent_today_raw, spent_this_month_raw = db.execute(spend_stmt).one()

    history_stmt = (
        select(
            Action.customer_id,
            Action.action_type,
            func.max(Action.created_at),
            func.count(Action.id),
        )
        .where(
            Action.merchant_id == merchant_id,
            Action.status == ActionExecutionStatus.EXECUTED,
            Action.customer_id.is_not(None),
        )
        .group_by(Action.customer_id, Action.action_type)
    )

    last_action_at: dict[tuple[UUID, PolicyActionType], datetime] = {}
    outreach_counts: dict[tuple[UUID, PolicyActionType], int] = {}
    for customer_id, action_type, max_created_at, count in db.execute(history_stmt).all():
        key = (customer_id, action_type)
        last_action_at[key] = max_created_at
        outreach_counts[key] = count

    return PolicyContext(
        merchant_id=merchant_id,
        as_of=as_of,
        spent_today=Decimal(spent_today_raw),
        spent_this_month=Decimal(spent_this_month_raw),
        last_action_at=last_action_at,
        outreach_counts=outreach_counts,
    )

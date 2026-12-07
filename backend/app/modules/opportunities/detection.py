"""
Phase 5 opportunity detection engine.

Converts Phase 4's on-demand growth signals into normalized,
persisted, ranked Opportunity rows. No LLM is involved anywhere in
this module; every number is either copied directly from a Phase 4
signal (itself pure SQL aggregation) or computed by the deterministic
formula in app.modules.opportunities.scoring.

DEDUPLICATION / DETERMINISM: each signal type produces at most one
opportunity per merchant (Phase 4's signals are already aggregate-per-
type, not per-entity). On each detection run, an existing "open"
(non-terminal-status) opportunity of the same (merchant_id, type) is
updated in place; only when no open opportunity of that type exists is
a new row inserted. This is enforced at the DB level by a partial
unique index (see the Phase 5 migration / Opportunity model), so
running the engine repeatedly against unchanged data always converges
to the same set of rows rather than accumulating duplicates.

WHEN THIS RUNS: there is no background scheduler yet, so the API layer
(app/routers/opportunities.py) invokes `run_detection` synchronously at
the top of each read endpoint before querying -- see that module's
`ensure_opportunities_detected` dependency.
"""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.enums import ActionStatus, OpportunityType, RiskLevel
from app.models.opportunity import OPEN_STATUSES, Opportunity
from app.modules.analytics.periods import resolve_period
from app.modules.analytics.revenue import get_revenue_summary
from app.modules.analytics.signals import generate_growth_signals
from app.modules.opportunities.scoring import (
    RECOMMENDED_ACTION_BY_TYPE,
    RISK_LEVEL_BY_TYPE,
    compute_priority_score,
    score_to_priority,
)

# The fixed analysis window the detection engine uses internally. Not
# exposed as an API parameter (see Phase 5 spec's endpoint list) --
# opportunities are a standing, periodically-refreshed view, not a
# per-request analytics query.
DETECTION_PERIOD_LABEL = "30d"

SIGNAL_TYPE_TO_OPPORTUNITY_TYPE = {
    "abandoned_cart_recovery": OpportunityType.ABANDONED_CART,
    "customer_reactivation": OpportunityType.REACTIVATION,
    "declining_product": OpportunityType.DECLINING_PRODUCT,
    "strong_product": OpportunityType.STRONG_PRODUCT,
    "cross_sell_opportunity": OpportunityType.CROSS_SELL,
    "upsell_opportunity": OpportunityType.UPSELL,
    "revenue_growth": OpportunityType.REVENUE_GROWTH,
    "revenue_decline": OpportunityType.REVENUE_DECLINE,
}


def _find_open_opportunity(db: Session, merchant_id: UUID, opp_type: OpportunityType) -> Opportunity | None:
    stmt = select(Opportunity).where(
        Opportunity.merchant_id == merchant_id,
        Opportunity.type == opp_type,
        Opportunity.status.in_(OPEN_STATUSES),
    )
    return db.execute(stmt).scalar_one_or_none()


def _signal_to_opportunity_fields(signal: dict, opp_type: OpportunityType, priority_score: Decimal) -> dict:
    type_key = opp_type.value
    return {
        "type": opp_type,
        "title": signal["title"],
        "affected_customer_ids": [str(cid) for cid in signal["customer_ids"]],
        "affected_product_ids": [str(pid) for pid in signal["product_ids"]],
        "estimated_revenue": signal["estimated_revenue_impact"],
        "estimated_cost": Decimal("0"),  # honestly unknown -- never fabricated
        "estimated_roi": None,  # cannot compute without real cost data
        "confidence": signal["confidence"],
        "reasoning": signal["description"],
        "recommended_action": RECOMMENDED_ACTION_BY_TYPE.get(type_key, {"action": "review"}),
        "risk_level": RiskLevel[RISK_LEVEL_BY_TYPE.get(type_key, "LOW")],
        "priority": score_to_priority(priority_score),
        "priority_score": priority_score,
        "supporting_metrics": signal["supporting_metric"],
        "evidence": signal["evidence"],
    }


def run_detection(db: Session, merchant_id: UUID) -> list[Opportunity]:
    """
    Runs the full detection pass for one merchant and upserts the
    resulting opportunities. Returns the list of Opportunity rows that
    were created or refreshed (does not include untouched, already-
    terminal opportunities from prior runs).

    Since there is no background scheduler, the API layer invokes this
    synchronously on every read -- so two concurrent requests for the
    same merchant (e.g. two widgets on the same page loading in
    parallel) can genuinely race: both see no existing open opportunity
    of a given type, both try to INSERT one, and the second hits the
    partial unique index (ux_opportunities_merchant_type_open) with an
    IntegrityError instead of finding-then-updating the first insert.
    A transaction-scoped Postgres advisory lock, keyed per merchant,
    serializes concurrent detection runs for the SAME merchant (never
    blocking different merchants) and is released automatically at
    commit/rollback -- no manual unlock needed.
    """
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"opportunity_detection:{merchant_id}"})

    period = resolve_period(period=DETECTION_PERIOD_LABEL, start_date=None, end_date=None)
    signals = generate_growth_signals(db, merchant_id, period)
    period_total_revenue = get_revenue_summary(db, merchant_id, period)["total_revenue"]

    touched: list[Opportunity] = []
    now = datetime.now(timezone.utc)

    for signal in signals:
        opp_type = SIGNAL_TYPE_TO_OPPORTUNITY_TYPE.get(signal["type"])
        if opp_type is None:
            continue  # unknown signal type -- skip rather than guess

        priority_score = compute_priority_score(
            estimated_revenue_impact=signal["estimated_revenue_impact"],
            confidence=signal["confidence"],
            opportunity_type=opp_type.value,
            period_total_revenue=period_total_revenue,
        )
        fields = _signal_to_opportunity_fields(signal, opp_type, priority_score)

        existing = _find_open_opportunity(db, merchant_id, opp_type)
        if existing is not None:
            for key, value in fields.items():
                setattr(existing, key, value)
            existing.updated_at = now
            touched.append(existing)
        else:
            new_opportunity = Opportunity(
                merchant_id=merchant_id,
                status=ActionStatus.DISCOVERED,
                created_at=now,
                updated_at=now,
                **fields,
            )
            db.add(new_opportunity)
            touched.append(new_opportunity)

    db.commit()
    for opp in touched:
        db.refresh(opp)
    return touched

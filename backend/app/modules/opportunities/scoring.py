"""
Deterministic priority scoring for detected opportunities.

FORMULA (documented per Phase 5 requirement):

    priority_score = 0.5 * revenue_impact_score
                    + 0.3 * confidence_score
                    + 0.2 * urgency_score

Where each component is on a 0-100 scale:

  revenue_impact_score = clamp(0, 100, (estimated_revenue_impact / period_total_revenue) * 500)
      i.e. an opportunity worth 20% of the period's total revenue scores 100.
      If period_total_revenue is 0, this component is 0 (never divides by zero).

  confidence_score = confidence * 100
      (confidence is already a 0-1 value produced by the Phase 4 signal
      generator, itself a function of supporting-evidence volume.)

  urgency_score = a fixed per-type base score (see URGENCY_BY_TYPE below),
      reflecting how time-sensitive that class of opportunity typically
      is (e.g. an abandoned cart goes stale quickly; a "revenue growth"
      signal is good news with no urgent action required).

The resulting 0-100 score is then bucketed into a priority level:
    >= 75  -> CRITICAL
    >= 55  -> HIGH
    >= 30  -> MEDIUM
    else   -> LOW

This is a fixed, auditable formula -- no machine learning, no LLM, and
no randomness. The same inputs always produce the same score.
"""
from decimal import Decimal

from app.models.enums import OpportunityPriority

URGENCY_BY_TYPE = {
    "abandoned_cart": Decimal("80"),
    "reactivation": Decimal("60"),
    "declining_product": Decimal("70"),
    "strong_product": Decimal("40"),
    "cross_sell": Decimal("50"),
    "upsell": Decimal("50"),
    "revenue_growth": Decimal("30"),
    "revenue_decline": Decimal("90"),
    "bundle": Decimal("40"),
}

REVENUE_IMPACT_WEIGHT = Decimal("0.5")
CONFIDENCE_WEIGHT = Decimal("0.3")
URGENCY_WEIGHT = Decimal("0.2")

CRITICAL_THRESHOLD = Decimal("75")
HIGH_THRESHOLD = Decimal("55")
MEDIUM_THRESHOLD = Decimal("30")


def _clamp(value: Decimal, lo: Decimal, hi: Decimal) -> Decimal:
    return max(lo, min(hi, value))


def compute_priority_score(
    estimated_revenue_impact: Decimal,
    confidence: Decimal,
    opportunity_type: str,
    period_total_revenue: Decimal,
) -> Decimal:
    if period_total_revenue > 0:
        revenue_impact_score = _clamp(
            (estimated_revenue_impact / period_total_revenue) * Decimal("500"), Decimal("0"), Decimal("100")
        )
    else:
        revenue_impact_score = Decimal("0")

    confidence_score = _clamp(confidence * 100, Decimal("0"), Decimal("100"))
    urgency_score = URGENCY_BY_TYPE.get(opportunity_type, Decimal("50"))

    score = (
        REVENUE_IMPACT_WEIGHT * revenue_impact_score
        + CONFIDENCE_WEIGHT * confidence_score
        + URGENCY_WEIGHT * urgency_score
    )
    return score.quantize(Decimal("0.01"))


def score_to_priority(score: Decimal) -> OpportunityPriority:
    if score >= CRITICAL_THRESHOLD:
        return OpportunityPriority.CRITICAL
    if score >= HIGH_THRESHOLD:
        return OpportunityPriority.HIGH
    if score >= MEDIUM_THRESHOLD:
        return OpportunityPriority.MEDIUM
    return OpportunityPriority.LOW


# A type's typical "risk of acting on it" -- distinct from priority/urgency.
# Kept simple and documented: informational/trend signals carry slightly
# more execution risk (e.g. margin implications) than direct, well-
# understood recovery actions.
RISK_LEVEL_BY_TYPE = {
    "abandoned_cart": "LOW",
    "reactivation": "LOW",
    "cross_sell": "LOW",
    "upsell": "LOW",
    "bundle": "LOW",
    "declining_product": "MEDIUM",
    "strong_product": "LOW",
    "revenue_growth": "LOW",
    "revenue_decline": "MEDIUM",
}

RECOMMENDED_ACTION_BY_TYPE = {
    "abandoned_cart": {"action": "create_campaign", "campaign_type": "abandoned_cart_recovery"},
    "reactivation": {"action": "create_campaign", "campaign_type": "reactivation"},
    "cross_sell": {"action": "create_campaign", "campaign_type": "cross_sell"},
    "upsell": {"action": "create_campaign", "campaign_type": "upsell"},
    "bundle": {"action": "create_campaign", "campaign_type": "bundle"},
    "declining_product": {"action": "review_product", "note": "Investigate pricing, inventory, or listing changes."},
    "strong_product": {"action": "review_product", "note": "Consider increasing inventory or promotional spend."},
    "revenue_growth": {"action": "monitor", "note": "No action required; continue monitoring."},
    "revenue_decline": {"action": "investigate", "note": "Review recent order/payment/product trends for root cause."},
}

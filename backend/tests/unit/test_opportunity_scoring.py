"""Pure unit tests for the deterministic priority-scoring formula -- no database required."""
from decimal import Decimal

from app.models.enums import OpportunityPriority
from app.modules.opportunities.scoring import compute_priority_score, score_to_priority


def test_score_to_priority_boundaries():
    assert score_to_priority(Decimal("75")) == OpportunityPriority.CRITICAL
    assert score_to_priority(Decimal("74.99")) == OpportunityPriority.HIGH
    assert score_to_priority(Decimal("55")) == OpportunityPriority.HIGH
    assert score_to_priority(Decimal("54.99")) == OpportunityPriority.MEDIUM
    assert score_to_priority(Decimal("30")) == OpportunityPriority.MEDIUM
    assert score_to_priority(Decimal("29.99")) == OpportunityPriority.LOW
    assert score_to_priority(Decimal("0")) == OpportunityPriority.LOW


def test_compute_priority_score_deterministic_repeat_calls():
    args = dict(
        estimated_revenue_impact=Decimal("50000"), confidence=Decimal("0.8"),
        opportunity_type="abandoned_cart", period_total_revenue=Decimal("1000000"),
    )
    score1 = compute_priority_score(**args)
    score2 = compute_priority_score(**args)
    assert score1 == score2


def test_compute_priority_score_never_exceeds_100():
    score = compute_priority_score(
        estimated_revenue_impact=Decimal("10000000"),  # far more than total revenue
        confidence=Decimal("1.0"),
        opportunity_type="revenue_decline",
        period_total_revenue=Decimal("1000"),
    )
    assert score <= Decimal("100")


def test_compute_priority_score_zero_period_revenue_no_division_by_zero():
    score = compute_priority_score(
        estimated_revenue_impact=Decimal("5000"),
        confidence=Decimal("0.5"),
        opportunity_type="cross_sell",
        period_total_revenue=Decimal("0"),
    )
    assert score >= Decimal("0")  # must not raise, must not be NaN


def test_compute_priority_score_higher_confidence_scores_higher():
    low_conf = compute_priority_score(
        estimated_revenue_impact=Decimal("10000"), confidence=Decimal("0.5"),
        opportunity_type="upsell", period_total_revenue=Decimal("100000"),
    )
    high_conf = compute_priority_score(
        estimated_revenue_impact=Decimal("10000"), confidence=Decimal("0.95"),
        opportunity_type="upsell", period_total_revenue=Decimal("100000"),
    )
    assert high_conf > low_conf


def test_compute_priority_score_higher_impact_scores_higher():
    low_impact = compute_priority_score(
        estimated_revenue_impact=Decimal("1000"), confidence=Decimal("0.8"),
        opportunity_type="upsell", period_total_revenue=Decimal("100000"),
    )
    high_impact = compute_priority_score(
        estimated_revenue_impact=Decimal("50000"), confidence=Decimal("0.8"),
        opportunity_type="upsell", period_total_revenue=Decimal("100000"),
    )
    assert high_impact > low_impact


def test_compute_priority_score_unknown_type_uses_default_urgency():
    score = compute_priority_score(
        estimated_revenue_impact=Decimal("1000"), confidence=Decimal("0.5"),
        opportunity_type="some_future_type_not_yet_mapped", period_total_revenue=Decimal("10000"),
    )
    assert score >= Decimal("0")

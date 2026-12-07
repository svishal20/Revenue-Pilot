"""
Phase 14 AI Revenue Recovery dashboard metrics -- computed live from
real `Payment`/`Action` rows for the current merchant, never persisted
or estimated.

FORMULAS (documented, not a black box):

  failed_payment_value = SUM(Payment.amount) WHERE status = FAILED
      The current, still-unrecovered leakage pool.

  recovered_revenue = SUM(Payment.amount) WHERE the payment is
      currently authorized/captured AND has at least one EXECUTED
      payment_recovery Action pointing at it (Action.payment_id).
      This is the project's one hard rule: an AI recommendation, a
      preview, or a SIMULATE-mode action never counts here -- only a
      real, successfully-created Razorpay Test Mode recovery action
      whose payment a real webhook has since confirmed paid.

  potential_revenue = failed_payment_value + recovered_revenue
      The total revenue that was EVER at risk of leaking for this
      merchant: what's still failed, plus what has already been
      recovered. Using only "currently failed" as the denominator
      would make recovery_rate shrink every time a payment is
      successfully recovered (it leaves the numerator's pool) --
      exactly backwards for a metric meant to show recovery progress.

  recovery_rate = recovered_revenue / potential_revenue,
      only when potential_revenue > 0 (never divide by zero).

  recovery_actions_total / _successful / _failed = counts of
      PAYMENT_RECOVERY Action rows by outcome. "successful" here means
      the EXECUTION attempt succeeded (a real Payment Link was
      created) -- NOT that the customer has paid yet; that's what
      recovered_revenue tracks separately.

  recovery_action_success_rate = successful / (successful + failed),
      only when that denominator > 0.
"""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.models.action import Action
from app.models.enums import ActionExecutionStatus, PaymentStatus, PolicyActionType
from app.models.payment import Payment
from app.schemas.dashboard import RevenueRecoveryMetricsOut

_RECOVERED_PAYMENT_STATUSES = (PaymentStatus.AUTHORIZED, PaymentStatus.CAPTURED)


def get_recovery_metrics(db: Session, merchant_id: UUID) -> RevenueRecoveryMetricsOut:
    failed_payment_value = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.merchant_id == merchant_id, Payment.status == PaymentStatus.FAILED
        )
    ).scalar_one()

    recoverable_payments = db.execute(
        select(func.count()).select_from(Payment).where(
            Payment.merchant_id == merchant_id, Payment.status == PaymentStatus.FAILED
        )
    ).scalar_one()

    executed_recovery_for_payment = (
        select(Action.id)
        .where(
            Action.payment_id == Payment.id,
            Action.action_type == PolicyActionType.PAYMENT_RECOVERY,
            Action.status == ActionExecutionStatus.EXECUTED,
        )
        .correlate(Payment)
    )
    recovered_revenue = db.execute(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.merchant_id == merchant_id,
            Payment.status.in_(_RECOVERED_PAYMENT_STATUSES),
            exists(executed_recovery_for_payment),
        )
    ).scalar_one()

    potential_revenue = Decimal(failed_payment_value) + Decimal(recovered_revenue)
    recovery_rate = (
        (Decimal(recovered_revenue) / potential_revenue).quantize(Decimal("0.0001"))
        if potential_revenue > 0
        else None
    )

    action_status_rows = db.execute(
        select(Action.status, func.count())
        .where(Action.merchant_id == merchant_id, Action.action_type == PolicyActionType.PAYMENT_RECOVERY)
        .group_by(Action.status)
    ).all()
    status_counts = {status: count for status, count in action_status_rows}
    recovery_actions_successful = status_counts.get(ActionExecutionStatus.EXECUTED, 0)
    recovery_actions_failed = status_counts.get(ActionExecutionStatus.FAILED, 0)
    recovery_actions_total = sum(status_counts.values())

    action_denom = recovery_actions_successful + recovery_actions_failed
    recovery_action_success_rate = (
        (Decimal(recovery_actions_successful) / Decimal(action_denom)).quantize(Decimal("0.0001"))
        if action_denom > 0
        else None
    )

    return RevenueRecoveryMetricsOut(
        failed_payment_value=Decimal(failed_payment_value),
        recovered_revenue=Decimal(recovered_revenue),
        potential_revenue=potential_revenue,
        recovery_rate=recovery_rate,
        recoverable_payments=recoverable_payments,
        recovery_actions_total=recovery_actions_total,
        recovery_actions_successful=recovery_actions_successful,
        recovery_actions_failed=recovery_actions_failed,
        recovery_action_success_rate=recovery_action_success_rate,
    )

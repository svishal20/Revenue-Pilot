import { useState } from "react";
import { Modal } from "../ui/Modal";
import { Button } from "../ui/Button";
import { Input, Label } from "../ui/Input";
import { Select } from "../ui/Select";
import { StatusBadge, RazorpayTestModeBadge } from "../ui/Badge";
import { previewAction, executeAction } from "../../lib/api/execution";
import { ApiError } from "../../lib/apiClient";
import { actionDisplayStatus, formatCurrency, formatDateTime } from "../../lib/format";
import type { ActionOut, PolicyActionType } from "../../types/api";

const ACTION_TYPES: PolicyActionType[] = [
  "discount_offer",
  "win_back_outreach",
  "loyalty_reward",
  "upsell_offer",
  "cross_sell_offer",
  "reactivation_offer",
];

interface Props {
  open: boolean;
  onClose: () => void;
  opportunityId?: string | null;
  customerId?: string | null;
  productId?: string | null;
  defaultActionType?: PolicyActionType;
  onExecuted?: (action: ActionOut) => void;
  /**
   * When set, this dialog switches into the Phase 13 real-recovery
   * flow: action_type is locked to "payment_recovery", mode is locked
   * to "live" (the only mode that action_type supports calling a real
   * Razorpay Test Mode Payment Link), and payment_id is sent so the
   * backend can re-validate this exact FAILED payment before ever
   * contacting Razorpay.
   */
  paymentId?: string | null;
  /** Only used for the payment-recovery flow's default discount input; the payment amount itself is server-authoritative. */
  paymentAmount?: string | null;
}

/**
 * The end-to-end Phase 8 flow in one dialog: fill in a proposed action
 * -> preview (persists an Action, runs the real policy engine) -> if
 * REQUIRES_REVIEW, approve -> execute (re-checks policy immediately
 * before executing) -> show the terminal result. Used from both the
 * Opportunities page (opportunity -> action) and the Actions page
 * (ad-hoc action).
 */
export function ActionWorkflowDialog({
  open,
  onClose,
  opportunityId,
  customerId,
  productId,
  defaultActionType = "discount_offer",
  onExecuted,
  paymentId = null,
  paymentAmount = null,
}: Props) {
  const isRecovery = !!paymentId;
  const [actionType, setActionType] = useState<PolicyActionType>(isRecovery ? "payment_recovery" : defaultActionType);
  const [discountPercent, setDiscountPercent] = useState(isRecovery ? "0" : "5");
  const [discountAmount, setDiscountAmount] = useState("0");
  const [estimatedCost, setEstimatedCost] = useState("100");
  const [marginPercent, setMarginPercent] = useState("30");
  const [approvedBy, setApprovedBy] = useState("merchant_owner");

  const [action, setAction] = useState<ActionOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function reset() {
    setAction(null);
    setError(null);
  }

  async function handlePreview() {
    setBusy(true);
    setError(null);
    try {
      // For a real Razorpay recovery, the action's "cost" IS the
      // incentive discount handed to the customer -- there is no
      // separate free-form estimated_cost field (see
      // propose_recovery_action / execution/service.py, which derives
      // the actual charge amount as payment.amount - discount).
      const result = await previewAction({
        action_type: actionType,
        opportunity_id: isRecovery ? null : opportunityId ?? null,
        customer_id: customerId ?? null,
        product_id: isRecovery ? null : productId ?? null,
        payment_id: isRecovery ? paymentId : null,
        discount_percent: discountPercent || "0",
        discount_amount: discountAmount || "0",
        estimated_cost: isRecovery ? discountAmount || "0" : estimatedCost || "0",
        margin_percent: isRecovery ? null : marginPercent || null,
        mode: isRecovery ? "live" : "simulate",
      });
      setAction(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to preview action.");
    } finally {
      setBusy(false);
    }
  }

  async function handleExecute() {
    if (!action) return;
    setBusy(true);
    setError(null);
    try {
      const result = await executeAction({
        action_id: action.id,
        approved_by: action.status === "requires_review" ? approvedBy : undefined,
      });
      setAction(result);
      onExecuted?.(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to execute action.");
    } finally {
      setBusy(false);
    }
  }

  const canExecute = action && ["previewed", "requires_review", "approved"].includes(action.status);

  return (
    <Modal
      open={open}
      onClose={() => {
        reset();
        onClose();
      }}
      title={isRecovery ? "Create Razorpay Recovery Action" : "Preview & Execute Action"}
      wide
    >
      {isRecovery ? (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-brand/20 bg-brand/5 p-3">
          <div className="text-sm text-ink">
            Recovering a failed payment of <span className="font-semibold">{formatCurrency(paymentAmount)}</span> via a
            real Razorpay Test Mode Payment Link.
          </div>
          <RazorpayTestModeBadge />
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <Label>Action type</Label>
          <Select
            value={actionType}
            disabled={!!action || isRecovery}
            onChange={(e) => setActionType(e.target.value as PolicyActionType)}
            className="w-full"
          >
            {(isRecovery ? (["payment_recovery"] as PolicyActionType[]) : ACTION_TYPES).map((t) => (
              <option key={t} value={t}>
                {t.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        </div>
        {!isRecovery ? (
          <div>
            <Label>Estimated cost</Label>
            <Input
              type="number"
              min="0"
              disabled={!!action}
              value={estimatedCost}
              onChange={(e) => setEstimatedCost(e.target.value)}
            />
          </div>
        ) : null}
        <div>
          <Label>{isRecovery ? "Recovery incentive discount %" : "Discount %"}</Label>
          <Input
            type="number"
            min="0"
            max="100"
            disabled={!!action}
            value={discountPercent}
            onChange={(e) => setDiscountPercent(e.target.value)}
          />
        </div>
        <div>
          <Label>{isRecovery ? "Recovery incentive discount amount" : "Discount amount"}</Label>
          <Input
            type="number"
            min="0"
            disabled={!!action}
            value={discountAmount}
            onChange={(e) => setDiscountAmount(e.target.value)}
          />
        </div>
        {!isRecovery ? (
          <div>
            <Label>Projected margin %</Label>
            <Input
              type="number"
              min="0"
              max="100"
              disabled={!!action}
              value={marginPercent}
              onChange={(e) => setMarginPercent(e.target.value)}
            />
          </div>
        ) : null}
      </div>
      {isRecovery ? (
        <p className="mt-2 text-xs text-ink-muted">
          Optional: offer a discount to the customer as a recovery incentive. Leave at 0 to charge the full failed
          amount. The Razorpay Payment Link amount is always computed server-side.
        </p>
      ) : null}

      {error ? <p className="mt-3 text-sm text-danger">{error}</p> : null}

      {action ? (
        <div className="mt-4 space-y-3 rounded-lg border border-border p-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-ink">Decision</span>
            <StatusBadge status={action.decision} />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-ink">Action status</span>
            <StatusBadge status={actionDisplayStatus(action.action_type, action.status)} />
          </div>
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">Reasons</p>
            <ul className="mt-1 list-inside list-disc space-y-1 text-sm text-ink">
              {action.decision_reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
          {action.status === "requires_review" && !action.approved_by ? (
            <div>
              <Label>Approver</Label>
              <Input value={approvedBy} onChange={(e) => setApprovedBy(e.target.value)} />
            </div>
          ) : null}
          {action.status === "executed" && isRecovery ? (
            <div className="space-y-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3">
              <p className="text-sm font-medium text-emerald-800">
                Razorpay Test Mode Payment Link created at {formatDateTime(action.executed_at)}.
              </p>
              {action.provider_payment_link_url ? (
                <a
                  href={action.provider_payment_link_url}
                  target="_blank"
                  rel="noreferrer"
                  className="block break-all text-sm font-medium text-brand hover:underline"
                >
                  {action.provider_payment_link_url}
                </a>
              ) : null}
              <p className="text-xs text-emerald-700">
                Provider reference: {action.provider_reference_id ?? "—"} · Status:{" "}
                {action.provider_status ?? "—"}
              </p>
            </div>
          ) : action.status === "executed" ? (
            <p className="text-sm text-emerald-700">Executed at {formatDateTime(action.executed_at)}.</p>
          ) : null}
          {action.status === "failed" ? (
            <p className="text-sm text-danger">Execution failed: {action.failure_reason}</p>
          ) : null}
          {action.status === "denied" ? (
            <p className="text-sm text-danger">This action was denied and cannot be executed.</p>
          ) : null}
        </div>
      ) : null}

      <div className="mt-5 flex justify-end gap-2">
        {!action ? (
          <Button onClick={handlePreview} disabled={busy}>
            {busy ? "Evaluating…" : isRecovery ? "Preview Recovery Action" : "Preview"}
          </Button>
        ) : (
          <>
            <Button variant="secondary" onClick={reset} disabled={busy}>
              Start over
            </Button>
            {canExecute ? (
              <Button onClick={handleExecute} disabled={busy}>
                {busy
                  ? "Executing…"
                  : action.status === "requires_review"
                  ? "Approve & Execute"
                  : isRecovery
                  ? "Create Razorpay Payment Link"
                  : "Execute"}
              </Button>
            ) : null}
          </>
        )}
      </div>
    </Modal>
  );
}

import { useState } from "react";
import { getPolicy, simulatePolicy } from "../lib/api/policies";
import { useAsync } from "../hooks/useAsync";
import { Card, CardTitle, CardValue } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState } from "../components/ui/States";
import { Badge, StatusBadge } from "../components/ui/Badge";
import { Select } from "../components/ui/Select";
import { Input, Label } from "../components/ui/Input";
import { Button } from "../components/ui/Button";
import { ApiError } from "../lib/apiClient";
import { formatDateTime } from "../lib/format";
import type { PolicyActionType, PolicySimulateResponse } from "../types/api";

const ACTION_TYPES: PolicyActionType[] = [
  "discount_offer",
  "win_back_outreach",
  "loyalty_reward",
  "upsell_offer",
  "cross_sell_offer",
  "reactivation_offer",
];

export function PoliciesPage() {
  const policy = useAsync(() => getPolicy(), []);

  const [actionType, setActionType] = useState<PolicyActionType>("discount_offer");
  const [discountPercent, setDiscountPercent] = useState("5");
  const [discountAmount, setDiscountAmount] = useState("0");
  const [estimatedCost, setEstimatedCost] = useState("100");
  const [marginPercent, setMarginPercent] = useState("30");
  const [result, setResult] = useState<PolicySimulateResponse | null>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSimulate() {
    setBusy(true);
    setSimError(null);
    setResult(null);
    try {
      const response = await simulatePolicy({
        action_type: actionType,
        discount_percent: discountPercent || "0",
        discount_amount: discountAmount || "0",
        estimated_cost: estimatedCost || "0",
        margin_percent: marginPercent || null,
      });
      setResult(response);
    } catch (err) {
      setSimError(err instanceof ApiError ? err.message : "Failed to simulate policy.");
    } finally {
      setBusy(false);
    }
  }

  if (policy.loading) return <LoadingState label="Loading policy…" />;
  if (policy.error) return <ErrorState message={policy.error} onRetry={policy.retry} />;
  if (!policy.data) return null;
  const p = policy.data;

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Policies</h1>
      <p className="mt-1 text-sm text-ink-muted">
        The guardrails the deterministic policy engine enforces before any action can execute.
      </p>

      <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardTitle>Max Discount %</CardTitle>
          <CardValue className="text-lg">{p.max_discount_percent}%</CardValue>
        </Card>
        <Card>
          <CardTitle>Max Discount Amount</CardTitle>
          <CardValue className="text-lg">₹{p.max_discount_amount}</CardValue>
        </Card>
        <Card>
          <CardTitle>Min Margin %</CardTitle>
          <CardValue className="text-lg">{p.min_margin_percent}%</CardValue>
        </Card>
        <Card>
          <CardTitle>Max Transaction Amount</CardTitle>
          <CardValue className="text-lg">₹{p.max_transaction_amount}</CardValue>
        </Card>
        <Card>
          <CardTitle>Daily Budget</CardTitle>
          <CardValue className="text-lg">₹{p.daily_budget}</CardValue>
        </Card>
        <Card>
          <CardTitle>Monthly Budget</CardTitle>
          <CardValue className="text-lg">₹{p.monthly_budget}</CardValue>
        </Card>
        <Card>
          <CardTitle>Cooldown</CardTitle>
          <CardValue className="text-lg">{p.cooldown_hours}h</CardValue>
        </Card>
        <Card>
          <CardTitle>Max Outreach Attempts</CardTitle>
          <CardValue className="text-lg">{p.max_outreach_attempts}</CardValue>
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card>
          <CardTitle>Approval Required</CardTitle>
          <div className="mt-2">
            <Badge tone={p.approval_required ? "warning" : "success"}>
              {p.approval_required ? "Every action needs review" : "Auto-approved when compliant"}
            </Badge>
          </div>
        </Card>
        <Card>
          <CardTitle>Blocked Action Types</CardTitle>
          <div className="mt-2 flex flex-wrap gap-1">
            {p.blocked_actions.length === 0 ? (
              <span className="text-sm text-ink-muted">None</span>
            ) : (
              p.blocked_actions.map((a) => (
                <Badge key={a} tone="danger">
                  {a.replace(/_/g, " ")}
                </Badge>
              ))
            )}
          </div>
        </Card>
        <Card>
          <CardTitle>Allowed Segments</CardTitle>
          <div className="mt-2 flex flex-wrap gap-1">
            {p.allowed_segments.length === 0 ? (
              <span className="text-sm text-ink-muted">All segments</span>
            ) : (
              p.allowed_segments.map((s) => <Badge key={s}>{s}</Badge>)
            )}
          </div>
        </Card>
      </div>
      <p className="mt-2 text-xs text-ink-muted">Last updated {formatDateTime(p.updated_at)}</p>

      <Card className="mt-6">
        <CardTitle>Simulate a Policy Decision</CardTitle>
        <p className="mt-1 text-sm text-ink-muted">
          Run a hypothetical action through the real policy engine — nothing is created or executed.
        </p>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <Label>Action type</Label>
            <Select value={actionType} onChange={(e) => setActionType(e.target.value as PolicyActionType)} className="w-full">
              {ACTION_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label>Discount %</Label>
            <Input type="number" min="0" max="100" value={discountPercent} onChange={(e) => setDiscountPercent(e.target.value)} />
          </div>
          <div>
            <Label>Discount amount</Label>
            <Input type="number" min="0" value={discountAmount} onChange={(e) => setDiscountAmount(e.target.value)} />
          </div>
          <div>
            <Label>Estimated cost</Label>
            <Input type="number" min="0" value={estimatedCost} onChange={(e) => setEstimatedCost(e.target.value)} />
          </div>
          <div>
            <Label>Projected margin %</Label>
            <Input type="number" min="0" max="100" value={marginPercent} onChange={(e) => setMarginPercent(e.target.value)} />
          </div>
        </div>
        <div className="mt-4">
          <Button onClick={handleSimulate} disabled={busy}>
            {busy ? "Evaluating…" : "Simulate"}
          </Button>
        </div>

        {simError ? <p className="mt-3 text-sm text-danger">{simError}</p> : null}

        {result ? (
          <div className="mt-4 rounded-lg border border-border p-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-ink">Decision</span>
              <StatusBadge status={result.decision} />
            </div>
            <ul className="mt-2 list-inside list-disc space-y-1 text-sm text-ink">
              {result.reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
        ) : null}
      </Card>
    </div>
  );
}

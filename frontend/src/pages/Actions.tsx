import { useState } from "react";
import { listActions, executeAction } from "../lib/api/execution";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Select } from "../components/ui/Select";
import { StatusBadge, RazorpayTestModeBadge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Modal } from "../components/ui/Modal";
import { Button } from "../components/ui/Button";
import { Input, Label } from "../components/ui/Input";
import { ActionWorkflowDialog } from "../components/actions/ActionWorkflowDialog";
import { ApiError } from "../lib/apiClient";
import { actionDisplayStatus, formatCurrency, formatDateTime, titleCase } from "../lib/format";
import type { ActionExecutionStatus, ActionOut, PolicyActionType } from "../types/api";

const STATUSES: ActionExecutionStatus[] = [
  "previewed",
  "denied",
  "requires_review",
  "approved",
  "executed",
  "failed",
  "cancelled",
];

const ACTION_TYPES: PolicyActionType[] = [
  "discount_offer",
  "win_back_outreach",
  "loyalty_reward",
  "upsell_offer",
  "cross_sell_offer",
  "reactivation_offer",
  "payment_recovery",
];

export function ActionsPage() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<ActionExecutionStatus | "">("");
  const [actionType, setActionType] = useState<PolicyActionType | "">("");
  const [selected, setSelected] = useState<ActionOut | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [approvedBy, setApprovedBy] = useState("merchant_owner");
  const [executing, setExecuting] = useState(false);
  const [execError, setExecError] = useState<string | null>(null);

  const list = useAsync(
    () => listActions({ page, page_size: 15, status: status || undefined, action_type: actionType || undefined }),
    [page, status, actionType]
  );

  async function handleExecuteSelected() {
    if (!selected) return;
    setExecuting(true);
    setExecError(null);
    try {
      const result = await executeAction({
        action_id: selected.id,
        approved_by: selected.status === "requires_review" ? approvedBy : undefined,
      });
      setSelected(result);
      list.retry();
    } catch (err) {
      setExecError(err instanceof ApiError ? err.message : "Failed to execute action.");
    } finally {
      setExecuting(false);
    }
  }

  const canExecute = selected && ["previewed", "requires_review", "approved"].includes(selected.status);

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">Actions</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Every action ever previewed or executed, with the exact policy decision behind it.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>New Action Preview</Button>
      </div>

      <div className="mt-6 flex flex-wrap gap-3">
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as ActionExecutionStatus | "");
            setPage(1);
          }}
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, " ")}
            </option>
          ))}
        </Select>
        <Select
          value={actionType}
          onChange={(e) => {
            setActionType(e.target.value as PolicyActionType | "");
            setPage(1);
          }}
        >
          <option value="">All action types</option>
          {ACTION_TYPES.map((t) => (
            <option key={t} value={t}>
              {titleCase(t)}
            </option>
          ))}
        </Select>
      </div>

      <div className="mt-4">
        {list.loading ? (
          <LoadingState label="Loading actions…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState
            title="No actions yet"
            description="Preview an action from an opportunity, or create one directly."
            action={<Button onClick={() => setCreateOpen(true)}>New Action Preview</Button>}
          />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Type</Th>
                  <Th>Decision</Th>
                  <Th>Status</Th>
                  <Th>Est. Cost</Th>
                  <Th>Mode</Th>
                  <Th>Provider</Th>
                  <Th>Created</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((a) => (
                  <TableRow key={a.id} className="cursor-pointer" onClick={() => setSelected(a)}>
                    <Td>{titleCase(a.action_type)}</Td>
                    <Td>
                      <StatusBadge status={a.decision} />
                    </Td>
                    <Td>
                      <StatusBadge status={actionDisplayStatus(a.action_type, a.status)} />
                    </Td>
                    <Td>{formatCurrency(a.estimated_cost)}</Td>
                    <Td>{a.mode}</Td>
                    <Td>
                      {a.action_type === "payment_recovery" ? (
                        <div className="flex flex-col gap-1">
                          <RazorpayTestModeBadge />
                          {a.provider_status ? <StatusBadge status={a.provider_status} /> : null}
                        </div>
                      ) : (
                        <span className="text-ink-muted">—</span>
                      )}
                    </Td>
                    <Td>{formatDateTime(a.created_at)}</Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination meta={list.data.meta} onPageChange={setPage} />
          </Card>
        )}
      </div>

      <Modal
        open={!!selected}
        onClose={() => {
          setSelected(null);
          setExecError(null);
        }}
        title="Action Detail"
        wide
        footer={
          canExecute ? (
            <Button onClick={handleExecuteSelected} disabled={executing}>
              {executing ? "Executing…" : selected?.status === "requires_review" ? "Approve & Execute" : "Execute"}
            </Button>
          ) : undefined
        }
      >
        {selected ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-xs text-ink-muted">Type</p>
                <p className="text-sm font-medium text-ink">{titleCase(selected.action_type)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Decision</p>
                <StatusBadge status={selected.decision} />
              </div>
              <div>
                <p className="text-xs text-ink-muted">Status</p>
                <StatusBadge status={actionDisplayStatus(selected.action_type, selected.status)} />
              </div>
              <div>
                <p className="text-xs text-ink-muted">Mode</p>
                <p className="text-sm font-medium text-ink">{selected.mode}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Discount</p>
                <p className="text-sm font-medium text-ink">
                  {selected.discount_percent}% / {formatCurrency(selected.discount_amount)}
                </p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Estimated Cost</p>
                <p className="text-sm font-medium text-ink">{formatCurrency(selected.estimated_cost)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Approved By</p>
                <p className="text-sm font-medium text-ink">{selected.approved_by ?? "—"}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Executed At</p>
                <p className="text-sm font-medium text-ink">{formatDateTime(selected.executed_at)}</p>
              </div>
            </div>

            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">Decision Reasons</p>
              <ul className="mt-1 list-inside list-disc space-y-1 text-sm text-ink">
                {selected.decision_reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>

            {selected.failure_reason ? (
              <p className="text-sm text-danger">Failure reason: {selected.failure_reason}</p>
            ) : null}

            {selected.action_type === "payment_recovery" ? (
              <div className="space-y-2 rounded-lg border border-border bg-surface-muted p-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-ink">Razorpay Recovery</span>
                  <RazorpayTestModeBadge />
                </div>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <p className="text-xs text-ink-muted">Provider Status</p>
                    <p className="font-medium text-ink">
                      {selected.provider_status ? <StatusBadge status={selected.provider_status} /> : "—"}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-ink-muted">Provider Reference</p>
                    <p className="break-all font-mono text-xs text-ink">{selected.provider_reference_id ?? "—"}</p>
                  </div>
                </div>
                {selected.provider_payment_link_url ? (
                  <div>
                    <p className="text-xs text-ink-muted">Recovery Payment Link</p>
                    <a
                      href={selected.provider_payment_link_url}
                      target="_blank"
                      rel="noreferrer"
                      className="break-all text-sm font-medium text-brand hover:underline"
                    >
                      {selected.provider_payment_link_url}
                    </a>
                  </div>
                ) : null}
              </div>
            ) : null}

            {selected.status === "requires_review" && !selected.approved_by ? (
              <div className="max-w-xs">
                <Label>Approver</Label>
                <Input value={approvedBy} onChange={(e) => setApprovedBy(e.target.value)} />
              </div>
            ) : null}

            {execError ? <p className="text-sm text-danger">{execError}</p> : null}

            <details className="rounded-lg border border-border p-3">
              <summary className="cursor-pointer text-xs font-medium uppercase tracking-wide text-ink-muted">
                Policy Snapshot
              </summary>
              <pre className="mt-2 overflow-x-auto text-xs text-ink-muted">
                {JSON.stringify(selected.policy_snapshot, null, 2)}
              </pre>
            </details>
          </div>
        ) : null}
      </Modal>

      <ActionWorkflowDialog
        open={createOpen}
        onClose={() => {
          setCreateOpen(false);
          list.retry();
        }}
      />
    </div>
  );
}

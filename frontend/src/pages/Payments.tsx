import { useState } from "react";
import { listPayments, listRecoveryOpportunities } from "../lib/api/payments";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { StatusBadge, RazorpayTestModeBadge, Badge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Button } from "../components/ui/Button";
import { ActionWorkflowDialog } from "../components/actions/ActionWorkflowDialog";
import { formatCurrency, formatDateTime, formatRelativeTime } from "../lib/format";
import type { RecoveryOpportunityOut } from "../types/api";

export function PaymentsPage() {
  const [page, setPage] = useState(1);
  const [recoveryTarget, setRecoveryTarget] = useState<RecoveryOpportunityOut | null>(null);
  const list = useAsync(() => listPayments({ page, page_size: 15 }), [page]);
  const opportunities = useAsync(() => listRecoveryOpportunities(10), []);

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Payments</h1>
      <p className="mt-1 text-sm text-ink-muted">Payment records linked to orders (Razorpay test-mode identifiers only).</p>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-ink-muted">Recovery Opportunities</h2>
        <RazorpayTestModeBadge />
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        Failed payments ranked by value and recency -- the same deterministic ranking the AI Growth Agent uses.
      </p>

      <div className="mt-3">
        {opportunities.loading ? (
          <LoadingState label="Loading recovery opportunities…" />
        ) : opportunities.error ? (
          <ErrorState message={opportunities.error} onRetry={opportunities.retry} />
        ) : !opportunities.data || opportunities.data.length === 0 ? (
          <EmptyState
            title="No recovery opportunities"
            description="There are currently no failed payments to recover for this merchant."
          />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Customer</Th>
                  <Th>Failed Amount</Th>
                  <Th>Segment</Th>
                  <Th>Failed</Th>
                  <Th>Recovery Score</Th>
                  <Th></Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {opportunities.data.map((o) => (
                  <TableRow key={o.payment_id}>
                    <Td>{o.customer_name ?? "Unknown customer"}</Td>
                    <Td className="font-medium">{formatCurrency(o.amount)}</Td>
                    <Td>{o.customer_segment ? <StatusBadge status={o.customer_segment} /> : "—"}</Td>
                    <Td>{formatRelativeTime(o.failed_at)}</Td>
                    <Td>
                      <Badge tone="brand">{Number(o.recovery_score).toFixed(0)}</Badge>
                    </Td>
                    <Td>
                      <Button
                        variant="secondary"
                        className="px-3 py-1.5 text-xs"
                        onClick={() => setRecoveryTarget(o)}
                      >
                        Create Recovery Action
                      </Button>
                    </Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        )}
      </div>

      <h2 className="mt-8 text-sm font-semibold uppercase tracking-wide text-ink-muted">All Payments</h2>

      <div className="mt-3">
        {list.loading ? (
          <LoadingState label="Loading payments…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No payments found" />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Payment</Th>
                  <Th>Order</Th>
                  <Th>Status</Th>
                  <Th>Amount</Th>
                  <Th>Razorpay Refs</Th>
                  <Th>Created</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((p) => (
                  <TableRow key={p.id}>
                    <Td className="font-mono text-xs">{p.id.slice(0, 8)}</Td>
                    <Td className="font-mono text-xs">{p.order_id.slice(0, 8)}</Td>
                    <Td>
                      <StatusBadge status={p.status} />
                    </Td>
                    <Td>{formatCurrency(p.amount)}</Td>
                    <Td className="max-w-[16rem]">
                      {p.razorpay_payment_link_id || p.razorpay_payment_id || p.razorpay_order_id ? (
                        <div className="flex flex-col gap-0.5 font-mono text-[11px] text-ink-muted">
                          {p.razorpay_payment_link_id ? <span>link: {p.razorpay_payment_link_id}</span> : null}
                          {p.razorpay_payment_id ? <span>pay: {p.razorpay_payment_id}</span> : null}
                          {p.razorpay_order_id ? <span>order: {p.razorpay_order_id}</span> : null}
                        </div>
                      ) : (
                        <span className="text-ink-muted">—</span>
                      )}
                    </Td>
                    <Td>{formatDateTime(p.created_at)}</Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination meta={list.data.meta} onPageChange={setPage} />
          </Card>
        )}
      </div>

      {recoveryTarget ? (
        <ActionWorkflowDialog
          open={!!recoveryTarget}
          onClose={() => setRecoveryTarget(null)}
          paymentId={recoveryTarget.payment_id}
          paymentAmount={recoveryTarget.amount}
          customerId={recoveryTarget.customer_id}
          onExecuted={() => {
            opportunities.retry();
            list.retry();
          }}
        />
      ) : null}
    </div>
  );
}

import { Link } from "react-router-dom";
import { getDashboard, getRecoveryMetrics } from "../lib/api/dashboard";
import { useAsync } from "../hooks/useAsync";
import { Card, CardTitle, CardValue } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState } from "../components/ui/States";
import { StatusBadge, RazorpayTestModeBadge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { formatCurrency, formatDateTime, formatNumber, formatPercent } from "../lib/format";

export function DashboardPage() {
  const { data, loading, error, retry } = useAsync(() => getDashboard(), []);
  const recovery = useAsync(() => getRecoveryMetrics(), []);

  if (loading) return <LoadingState label="Loading dashboard…" />;
  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return null;

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Dashboard</h1>
      <p className="mt-1 text-sm text-ink-muted">
        Real-time revenue, order, and customer metrics for Aarambh Lifestyle.
      </p>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-ink-muted">AI Revenue Recovery</h2>
        <RazorpayTestModeBadge />
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        Potential and estimated figures are ranking/estimation heuristics, not guarantees. Recovered Revenue
        counts only executed recovery actions confirmed by a real Razorpay Test Mode payment.
      </p>

      {recovery.loading ? (
        <div className="mt-4">
          <LoadingState label="Loading recovery metrics…" />
        </div>
      ) : recovery.error ? (
        <div className="mt-4">
          <ErrorState message={recovery.error} onRetry={recovery.retry} />
        </div>
      ) : recovery.data ? (
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardTitle>Potential Revenue</CardTitle>
            <CardValue>{formatCurrency(recovery.data.potential_revenue)}</CardValue>
            <p className="mt-1 text-xs text-ink-muted">Total value of currently recoverable failed payments</p>
          </Card>
          <Card>
            <CardTitle>Recovered Revenue</CardTitle>
            <CardValue className="text-emerald-600">{formatCurrency(recovery.data.recovered_revenue)}</CardValue>
            <p className="mt-1 text-xs text-ink-muted">Confirmed by Razorpay -- executed &amp; authorized/captured</p>
          </Card>
          <Card>
            <CardTitle>Recovery Rate</CardTitle>
            <CardValue>
              {recovery.data.recovery_rate === null ? "—" : formatPercent(Number(recovery.data.recovery_rate) * 100)}
            </CardValue>
            <p className="mt-1 text-xs text-ink-muted">Recovered ÷ potential revenue</p>
          </Card>
          <Card>
            <CardTitle>Recoverable Payments</CardTitle>
            <CardValue>{formatNumber(recovery.data.recoverable_payments)}</CardValue>
            <p className="mt-1 text-xs text-ink-muted">
              {formatCurrency(recovery.data.failed_payment_value)} in failed payment value
            </p>
          </Card>
        </div>
      ) : null}

      {recovery.data && recovery.data.recovery_actions_total > 0 ? (
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Card>
            <CardTitle>Recovery Actions</CardTitle>
            <CardValue className="text-lg">{formatNumber(recovery.data.recovery_actions_total)}</CardValue>
          </Card>
          <Card>
            <CardTitle>Successful / Failed</CardTitle>
            <CardValue className="text-lg">
              {formatNumber(recovery.data.recovery_actions_successful)} / {formatNumber(recovery.data.recovery_actions_failed)}
            </CardValue>
          </Card>
          <Card>
            <CardTitle>Action Success Rate</CardTitle>
            <CardValue className="text-lg">
              {recovery.data.recovery_action_success_rate === null
                ? "—"
                : formatPercent(Number(recovery.data.recovery_action_success_rate) * 100)}
            </CardValue>
          </Card>
        </div>
      ) : null}

      <h2 className="mt-8 text-sm font-semibold uppercase tracking-wide text-ink-muted">Store Overview</h2>

      <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardTitle>Total Revenue</CardTitle>
          <CardValue>{formatCurrency(data.total_revenue)}</CardValue>
        </Card>
        <Card>
          <CardTitle>Total Orders</CardTitle>
          <CardValue>{formatNumber(data.total_orders)}</CardValue>
          <p className="mt-1 text-xs text-ink-muted">{formatNumber(data.completed_orders)} completed</p>
        </Card>
        <Card>
          <CardTitle>Total Customers</CardTitle>
          <CardValue>{formatNumber(data.total_customers)}</CardValue>
        </Card>
        <Card>
          <CardTitle>Conversion Rate</CardTitle>
          <CardValue>{formatPercent(data.conversion_rate)}</CardValue>
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardTitle>Average Order Value</CardTitle>
          <CardValue className="text-lg">{formatCurrency(data.average_order_value)}</CardValue>
        </Card>
        <Card>
          <CardTitle>Abandoned Carts</CardTitle>
          <CardValue className="text-lg">{formatNumber(data.abandoned_orders)}</CardValue>
          <p className="mt-1 text-xs text-ink-muted">{formatCurrency(data.abandoned_cart_value)} recoverable</p>
        </Card>
        <Card className="sm:col-span-2 lg:col-span-2">
          <CardTitle>Payment Status Breakdown</CardTitle>
          <div className="mt-2 flex flex-wrap gap-2">
            {data.payment_status_breakdown.map((row) => (
              <StatusBadge key={row.status} status={`${row.status} (${row.count})`} />
            ))}
          </div>
        </Card>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="p-0">
          <div className="border-b border-border px-5 py-4">
            <CardTitle>Top Products</CardTitle>
          </div>
          <Table>
            <TableHead>
              <TableRow>
                <Th>Product</Th>
                <Th>Units Sold</Th>
                <Th>Revenue</Th>
              </TableRow>
            </TableHead>
            <TableBody>
              {data.top_products.length === 0 ? (
                <TableRow>
                  <Td colSpan={3} className="text-center text-ink-muted">
                    No product sales yet.
                  </Td>
                </TableRow>
              ) : (
                data.top_products.map((p) => (
                  <TableRow key={p.product_id}>
                    <Td>
                      <Link to="/products" className="text-brand hover:underline">
                        {p.name}
                      </Link>
                    </Td>
                    <Td>{formatNumber(p.quantity_sold)}</Td>
                    <Td>{formatCurrency(p.revenue)}</Td>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </Card>

        <Card className="p-0">
          <div className="border-b border-border px-5 py-4">
            <CardTitle>Recent Orders</CardTitle>
          </div>
          <Table>
            <TableHead>
              <TableRow>
                <Th>Order</Th>
                <Th>Status</Th>
                <Th>Total</Th>
                <Th>Placed</Th>
              </TableRow>
            </TableHead>
            <TableBody>
              {data.recent_orders.length === 0 ? (
                <TableRow>
                  <Td colSpan={4} className="text-center text-ink-muted">
                    No orders yet.
                  </Td>
                </TableRow>
              ) : (
                data.recent_orders.map((o) => (
                  <TableRow key={o.id}>
                    <Td className="font-mono text-xs">{o.id.slice(0, 8)}</Td>
                    <Td>
                      <StatusBadge status={o.status} />
                    </Td>
                    <Td>{formatCurrency(o.total)}</Td>
                    <Td>{formatDateTime(o.created_at)}</Td>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </Card>
      </div>
    </div>
  );
}

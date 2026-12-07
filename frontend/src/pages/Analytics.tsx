import { useState } from "react";
import { getOverview, getProductAnalytics, getRevenueAnalytics, getOpportunitySignals } from "../lib/api/analytics";
import { useAsync } from "../hooks/useAsync";
import { Card, CardTitle, CardValue } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Select } from "../components/ui/Select";
import { LineChart } from "../components/ui/Chart";
import { Badge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { formatCurrency, formatNumber, formatPercent, toNumber } from "../lib/format";
import type { Period } from "../types/api";

const PERIODS: { value: Period; label: string }[] = [
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
  { value: "90d", label: "Last 90 days" },
];

export function AnalyticsPage() {
  const [period, setPeriod] = useState<Period>("30d");

  const overview = useAsync(() => getOverview({ period }), [period]);
  const revenue = useAsync(() => getRevenueAnalytics({ period, granularity: "day" }), [period]);
  const products = useAsync(() => getProductAnalytics({ period, limit: 5 }), [period]);
  const signals = useAsync(() => getOpportunitySignals({ period }), [period]);

  const loading = overview.loading || revenue.loading || products.loading || signals.loading;
  const error = overview.error || revenue.error || products.error || signals.error;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-ink">Analytics</h1>
          <p className="mt-1 text-sm text-ink-muted">Deterministic growth signals computed directly from real data.</p>
        </div>
        <Select value={period} onChange={(e) => setPeriod(e.target.value as Period)}>
          {PERIODS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </Select>
      </div>

      {loading ? (
        <div className="mt-6">
          <LoadingState label="Crunching the numbers…" />
        </div>
      ) : error ? (
        <div className="mt-6">
          <ErrorState message={error} onRetry={() => { overview.retry(); revenue.retry(); products.retry(); signals.retry(); }} />
        </div>
      ) : (
        <>
          <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardTitle>Revenue ({overview.data!.period.label})</CardTitle>
              <CardValue>{formatCurrency(overview.data!.revenue.total_revenue)}</CardValue>
              <p className="mt-1 text-xs text-ink-muted">
                {overview.data!.revenue.growth_rate_percent === null
                  ? "No prior period to compare"
                  : `${toNumber(overview.data!.revenue.growth_rate_percent) >= 0 ? "+" : ""}${formatPercent(overview.data!.revenue.growth_rate_percent)} vs. previous period`}
              </p>
            </Card>
            <Card>
              <CardTitle>New Customers</CardTitle>
              <CardValue>{formatNumber(overview.data!.customers.new_customers)}</CardValue>
              <p className="mt-1 text-xs text-ink-muted">{formatNumber(overview.data!.customers.active_customers)} active</p>
            </Card>
            <Card>
              <CardTitle>Avg. Lifetime Value</CardTitle>
              <CardValue>{formatCurrency(overview.data!.customers.average_lifetime_value)}</CardValue>
            </Card>
            <Card>
              <CardTitle>Abandoned Cart Value</CardTitle>
              <CardValue>{formatCurrency(overview.data!.abandoned_carts.total_value)}</CardValue>
              <p className="mt-1 text-xs text-ink-muted">
                {formatCurrency(overview.data!.abandoned_carts.recovery_opportunity_value)} recoverable
              </p>
            </Card>
          </div>

          <Card className="mt-6">
            <CardTitle>Revenue Trend</CardTitle>
            <div className="mt-4">
              <LineChart
                points={revenue.data!.series.map((p) => ({ label: p.date.slice(5), value: toNumber(p.revenue) }))}
                valueFormatter={formatCurrency}
              />
            </div>
          </Card>

          <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="p-0">
              <div className="border-b border-border px-5 py-4">
                <CardTitle>Top Products by Revenue</CardTitle>
              </div>
              <Table>
                <TableHead>
                  <TableRow>
                    <Th>Product</Th>
                    <Th>Units</Th>
                    <Th>Revenue</Th>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {products.data!.top_by_revenue.length === 0 ? (
                    <TableRow>
                      <Td colSpan={3} className="text-center text-ink-muted">No data.</Td>
                    </TableRow>
                  ) : (
                    products.data!.top_by_revenue.map((p) => (
                      <TableRow key={p.product_id}>
                        <Td>{p.name}</Td>
                        <Td>{formatNumber(p.units_sold)}</Td>
                        <Td>{formatCurrency(p.revenue)}</Td>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </Card>

            <Card className="p-0">
              <div className="border-b border-border px-5 py-4">
                <CardTitle>Growth Signals</CardTitle>
              </div>
              <div className="max-h-80 space-y-3 overflow-y-auto p-4">
                {signals.data!.signals.length === 0 ? (
                  <EmptyState title="No growth signals" description="Nothing actionable was detected for this period." />
                ) : (
                  signals.data!.signals.map((s, i) => (
                    <div key={i} className="rounded-lg border border-border p-3">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-sm font-medium text-ink">{s.title}</p>
                        <Badge tone={s.priority === "high" ? "danger" : s.priority === "medium" ? "warning" : "neutral"}>
                          {s.priority}
                        </Badge>
                      </div>
                      <p className="mt-1 text-xs text-ink-muted">{s.description}</p>
                      <p className="mt-2 text-xs font-medium text-brand">
                        Est. impact: {formatCurrency(s.estimated_revenue_impact)}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

import { useState } from "react";
import { listOpportunities, getOpportunitySummary } from "../lib/api/opportunities";
import { useAsync } from "../hooks/useAsync";
import { Card, CardTitle, CardValue } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Select } from "../components/ui/Select";
import { Badge, StatusBadge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Modal } from "../components/ui/Modal";
import { Button } from "../components/ui/Button";
import { ActionWorkflowDialog } from "../components/actions/ActionWorkflowDialog";
import { formatCurrency, formatPercent, formatDate, titleCase } from "../lib/format";
import type { OpportunityOut, OpportunityPriority, OpportunityType } from "../types/api";

const PRIORITY_TONE: Record<OpportunityPriority, "danger" | "warning" | "info" | "neutral"> = {
  critical: "danger",
  high: "warning",
  medium: "info",
  low: "neutral",
};

export function OpportunitiesPage() {
  const [page, setPage] = useState(1);
  const [type, setType] = useState<OpportunityType | "">("");
  const [priority, setPriority] = useState<OpportunityPriority | "">("");
  const [sortBy, setSortBy] = useState<"priority" | "impact" | "confidence">("priority");
  const [detail, setDetail] = useState<OpportunityOut | null>(null);
  const [workflowFor, setWorkflowFor] = useState<OpportunityOut | null>(null);

  const summary = useAsync(() => getOpportunitySummary(), []);
  const list = useAsync(
    () =>
      listOpportunities({
        page,
        page_size: 10,
        type: type || undefined,
        priority: priority || undefined,
        sort_by: sortBy,
      }),
    [page, type, priority, sortBy]
  );

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Opportunities</h1>
      <p className="mt-1 text-sm text-ink-muted">
        Ranked, deduplicated growth opportunities detected from real merchant data.
      </p>

      {summary.loading ? null : summary.error ? (
        <div className="mt-4">
          <ErrorState message={summary.error} onRetry={summary.retry} />
        </div>
      ) : summary.data ? (
        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardTitle>Total Opportunities</CardTitle>
            <CardValue>{summary.data.total_opportunities}</CardValue>
          </Card>
          <Card>
            <CardTitle>Estimated Revenue Impact</CardTitle>
            <CardValue>{formatCurrency(summary.data.total_estimated_revenue_impact)}</CardValue>
          </Card>
          <Card>
            <CardTitle>Critical / High Priority</CardTitle>
            <CardValue>
              {(summary.data.by_priority["critical"] ?? 0) + (summary.data.by_priority["high"] ?? 0)}
            </CardValue>
          </Card>
          <Card>
            <CardTitle>Types Detected</CardTitle>
            <CardValue>{Object.keys(summary.data.by_type).length}</CardValue>
          </Card>
        </div>
      ) : null}

      <div className="mt-6 flex flex-wrap gap-3">
        <Select value={type} onChange={(e) => { setType(e.target.value as OpportunityType | ""); setPage(1); }}>
          <option value="">All types</option>
          {["abandoned_cart", "reactivation", "cross_sell", "upsell", "bundle", "declining_product", "strong_product", "revenue_growth", "revenue_decline"].map(
            (t) => (
              <option key={t} value={t}>
                {titleCase(t)}
              </option>
            )
          )}
        </Select>
        <Select value={priority} onChange={(e) => { setPriority(e.target.value as OpportunityPriority | ""); setPage(1); }}>
          <option value="">All priorities</option>
          {["critical", "high", "medium", "low"].map((p) => (
            <option key={p} value={p}>
              {titleCase(p)}
            </option>
          ))}
        </Select>
        <Select value={sortBy} onChange={(e) => setSortBy(e.target.value as typeof sortBy)}>
          <option value="priority">Sort by priority</option>
          <option value="impact">Sort by impact</option>
          <option value="confidence">Sort by confidence</option>
        </Select>
      </div>

      <div className="mt-4">
        {list.loading ? (
          <LoadingState label="Loading opportunities…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No opportunities match these filters" description="Try widening your filters, or check back after more merchant activity." />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Title</Th>
                  <Th>Type</Th>
                  <Th>Priority</Th>
                  <Th>Confidence</Th>
                  <Th>Est. Impact</Th>
                  <Th>Status</Th>
                  <Th></Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((opp) => (
                  <TableRow key={opp.id} className="cursor-pointer" onClick={() => setDetail(opp)}>
                    <Td className="max-w-xs truncate font-medium">{opp.title}</Td>
                    <Td>{titleCase(opp.type)}</Td>
                    <Td>
                      <Badge tone={PRIORITY_TONE[opp.priority]}>{opp.priority}</Badge>
                    </Td>
                    <Td>{formatPercent(Number(opp.confidence) * 100)}</Td>
                    <Td>{formatCurrency(opp.estimated_revenue)}</Td>
                    <Td>
                      <StatusBadge status={opp.status} />
                    </Td>
                    <Td>
                      <Button
                        variant="secondary"
                        className="px-3 py-1.5 text-xs"
                        onClick={(e) => {
                          e.stopPropagation();
                          setWorkflowFor(opp);
                        }}
                      >
                        Preview Action
                      </Button>
                    </Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination meta={list.data.meta} onPageChange={setPage} />
          </Card>
        )}
      </div>

      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail?.title ?? ""} wide>
        {detail ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Badge tone={PRIORITY_TONE[detail.priority]}>{detail.priority} priority</Badge>
              <StatusBadge status={detail.status} />
              <StatusBadge status={detail.risk_level} />
              <Badge>score {Number(detail.priority_score).toFixed(0)}</Badge>
            </div>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-xs text-ink-muted">Est. Revenue Impact</p>
                <p className="text-sm font-medium text-ink">{formatCurrency(detail.estimated_revenue)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Est. Cost</p>
                <p className="text-sm font-medium text-ink">{formatCurrency(detail.estimated_cost)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Confidence</p>
                <p className="text-sm font-medium text-ink">{formatPercent(Number(detail.confidence) * 100)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Detected</p>
                <p className="text-sm font-medium text-ink">{formatDate(detail.created_at)}</p>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">Reasoning</p>
              <p className="mt-1 text-sm text-ink">{detail.reasoning}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">Affected</p>
              <p className="mt-1 text-sm text-ink">
                {detail.affected_customer_ids.length} customer(s), {detail.affected_product_ids.length} product(s)
              </p>
            </div>
            <div className="flex justify-end">
              <Button
                onClick={() => {
                  setWorkflowFor(detail);
                  setDetail(null);
                }}
              >
                Preview Action for this Opportunity
              </Button>
            </div>
          </div>
        ) : null}
      </Modal>

      {workflowFor ? (
        <ActionWorkflowDialog
          open={!!workflowFor}
          onClose={() => setWorkflowFor(null)}
          opportunityId={workflowFor.id}
          customerId={workflowFor.affected_customer_ids[0] ?? null}
          productId={workflowFor.affected_product_ids[0] ?? null}
        />
      ) : null}
    </div>
  );
}

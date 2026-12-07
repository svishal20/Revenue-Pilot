import { useState } from "react";
import { listCampaigns, listCampaignTargets } from "../lib/api/campaigns";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Select } from "../components/ui/Select";
import { StatusBadge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Modal } from "../components/ui/Modal";
import { formatCurrency, formatDate, titleCase } from "../lib/format";
import type { CampaignOut, CampaignStatus } from "../types/api";

const STATUSES: CampaignStatus[] = ["draft", "active", "completed", "cancelled"];

export function CampaignsPage() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<CampaignStatus | "">("");
  const [selected, setSelected] = useState<CampaignOut | null>(null);

  const list = useAsync(
    () => listCampaigns({ page, page_size: 15, status: status || undefined }),
    [page, status]
  );
  const targets = useAsync(
    () => (selected ? listCampaignTargets(selected.id, { page_size: 20 }) : Promise.resolve(null)),
    [selected?.id]
  );

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Campaigns</h1>
      <p className="mt-1 text-sm text-ink-muted">Marketing campaign history, budgets, and targets.</p>

      <div className="mt-6 flex flex-wrap gap-3">
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as CampaignStatus | "");
            setPage(1);
          }}
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </Select>
      </div>

      <div className="mt-4">
        {list.loading ? (
          <LoadingState label="Loading campaigns…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No campaigns found" />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Name</Th>
                  <Th>Type</Th>
                  <Th>Budget</Th>
                  <Th>Discount</Th>
                  <Th>Status</Th>
                  <Th>Created</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((c) => (
                  <TableRow key={c.id} className="cursor-pointer" onClick={() => setSelected(c)}>
                    <Td className="font-medium">{c.name}</Td>
                    <Td>{titleCase(c.type)}</Td>
                    <Td>{formatCurrency(c.budget)}</Td>
                    <Td>{c.discount_percent ? `${c.discount_percent}%` : "—"}</Td>
                    <Td>
                      <StatusBadge status={c.status} />
                    </Td>
                    <Td>{formatDate(c.created_at)}</Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination meta={list.data.meta} onPageChange={setPage} />
          </Card>
        )}
      </div>

      <Modal open={!!selected} onClose={() => setSelected(null)} title={selected?.name ?? ""} wide>
        {selected ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-xs text-ink-muted">Type</p>
                <p className="text-sm font-medium text-ink">{titleCase(selected.type)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Budget</p>
                <p className="text-sm font-medium text-ink">{formatCurrency(selected.budget)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Status</p>
                <StatusBadge status={selected.status} />
              </div>
              <div>
                <p className="text-xs text-ink-muted">Created</p>
                <p className="text-sm font-medium text-ink">{formatDate(selected.created_at)}</p>
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-muted">Targets</p>
              {targets.loading ? (
                <LoadingState label="Loading targets…" />
              ) : targets.error ? (
                <ErrorState message={targets.error} onRetry={targets.retry} />
              ) : !targets.data || targets.data.items.length === 0 ? (
                <EmptyState title="No targets yet" />
              ) : (
                <>
                  <Table>
                    <TableHead>
                      <TableRow>
                        <Th>Customer</Th>
                        <Th>Status</Th>
                        <Th>Added</Th>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {targets.data.items.map((t) => (
                        <TableRow key={t.id}>
                          <Td className="font-mono text-xs">{t.customer_id.slice(0, 8)}</Td>
                          <Td>
                            <StatusBadge status={t.status} />
                          </Td>
                          <Td>{formatDate(t.created_at)}</Td>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                  <p className="mt-2 text-xs text-ink-muted">
                    Showing {targets.data.items.length} of {targets.data.meta.total_items} targets.
                  </p>
                </>
              )}
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

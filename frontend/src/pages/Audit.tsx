import { useState } from "react";
import { listAuditLogs } from "../lib/api/audit";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Input } from "../components/ui/Input";
import { Badge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Modal } from "../components/ui/Modal";
import { formatDateTime } from "../lib/format";
import type { AuditLogOut } from "../types/api";

export function AuditPage() {
  const [page, setPage] = useState(1);
  const [eventType, setEventType] = useState("");
  const [entityType, setEntityType] = useState("");
  const [selected, setSelected] = useState<AuditLogOut | null>(null);

  const list = useAsync(
    () => listAuditLogs({ page, page_size: 20, event_type: eventType || undefined, entity_type: entityType || undefined }),
    [page, eventType, entityType]
  );

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Audit Log</h1>
      <p className="mt-1 text-sm text-ink-muted">
        Append-only trail of every policy decision, execution, and system event. Read-only by construction.
      </p>

      <div className="mt-6 flex flex-wrap gap-3">
        <Input
          placeholder="Filter by event type…"
          value={eventType}
          onChange={(e) => {
            setEventType(e.target.value);
            setPage(1);
          }}
          className="w-full max-w-xs"
        />
        <Input
          placeholder="Filter by entity type…"
          value={entityType}
          onChange={(e) => {
            setEntityType(e.target.value);
            setPage(1);
          }}
          className="w-full max-w-xs"
        />
      </div>

      <div className="mt-4">
        {list.loading ? (
          <LoadingState label="Loading audit log…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No audit entries found" description="Try clearing your filters, or take an action to generate one." />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Event</Th>
                  <Th>Entity</Th>
                  <Th>Actor</Th>
                  <Th>Timestamp</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((log) => (
                  <TableRow key={log.id} className="cursor-pointer" onClick={() => setSelected(log)}>
                    <Td className="font-medium">{log.event_type}</Td>
                    <Td>
                      <Badge tone="info">{log.entity_type}</Badge>
                    </Td>
                    <Td>{log.actor_type}</Td>
                    <Td>{formatDateTime(log.created_at)}</Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination meta={list.data.meta} onPageChange={setPage} />
          </Card>
        )}
      </div>

      <Modal open={!!selected} onClose={() => setSelected(null)} title="Audit Entry" wide>
        {selected ? (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              <div>
                <p className="text-xs text-ink-muted">Event Type</p>
                <p className="text-sm font-medium text-ink">{selected.event_type}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Entity</p>
                <p className="text-sm font-medium text-ink">
                  {selected.entity_type} {selected.entity_id ? `(${selected.entity_id.slice(0, 8)})` : ""}
                </p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Actor</p>
                <p className="text-sm font-medium text-ink">{selected.actor_type}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Timestamp</p>
                <p className="text-sm font-medium text-ink">{formatDateTime(selected.created_at)}</p>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">Metadata</p>
              <pre className="mt-1 overflow-x-auto rounded-lg bg-surface-muted p-3 text-xs text-ink-muted">
                {JSON.stringify(selected.metadata_json, null, 2)}
              </pre>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

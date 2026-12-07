import { useState } from "react";
import { listCustomers, listCustomerOrders } from "../lib/api/customers";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Select } from "../components/ui/Select";
import { Input } from "../components/ui/Input";
import { StatusBadge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Modal } from "../components/ui/Modal";
import { formatCurrency, formatDate } from "../lib/format";
import type { CustomerDetailOut, CustomerSegment } from "../types/api";

const SEGMENTS: CustomerSegment[] = ["new", "active", "at_risk", "churned", "vip"];

export function CustomersPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [segment, setSegment] = useState<CustomerSegment | "">("");
  const [selected, setSelected] = useState<CustomerDetailOut | null>(null);

  const list = useAsync(
    () => listCustomers({ page, page_size: 15, search: search || undefined, segment: segment || undefined }),
    [page, search, segment]
  );

  const orders = useAsync(
    () => (selected ? listCustomerOrders(selected.id, { page_size: 10 }) : Promise.resolve(null)),
    [selected?.id]
  );

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Customers</h1>
      <p className="mt-1 text-sm text-ink-muted">Real customer records with segment and lifetime value.</p>

      <div className="mt-6 flex flex-wrap gap-3">
        <Input
          placeholder="Search by name or email…"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          className="w-full max-w-xs"
        />
        <Select
          value={segment}
          onChange={(e) => {
            setSegment(e.target.value as CustomerSegment | "");
            setPage(1);
          }}
        >
          <option value="">All segments</option>
          {SEGMENTS.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </Select>
      </div>

      <div className="mt-4">
        {list.loading ? (
          <LoadingState label="Loading customers…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No customers found" description="Try a different search term or segment filter." />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Name</Th>
                  <Th>Email</Th>
                  <Th>Segment</Th>
                  <Th>Lifetime Value</Th>
                  <Th>Last Order</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((c) => (
                  <TableRow key={c.id} className="cursor-pointer" onClick={() => setSelected(c)}>
                    <Td className="font-medium">{c.name}</Td>
                    <Td className="text-ink-muted">{c.email}</Td>
                    <Td>
                      <StatusBadge status={c.segment} />
                    </Td>
                    <Td>{formatCurrency(c.lifetime_value)}</Td>
                    <Td>{formatDate(c.last_order_at)}</Td>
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
                <p className="text-xs text-ink-muted">Segment</p>
                <StatusBadge status={selected.segment} />
              </div>
              <div>
                <p className="text-xs text-ink-muted">Lifetime Value</p>
                <p className="text-sm font-medium text-ink">{formatCurrency(selected.lifetime_value)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">First Order</p>
                <p className="text-sm font-medium text-ink">{formatDate(selected.first_order_at)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Last Order</p>
                <p className="text-sm font-medium text-ink">{formatDate(selected.last_order_at)}</p>
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-muted">Order History</p>
              {orders.loading ? (
                <LoadingState label="Loading orders…" />
              ) : orders.error ? (
                <ErrorState message={orders.error} onRetry={orders.retry} />
              ) : !orders.data || orders.data.items.length === 0 ? (
                <EmptyState title="No orders yet" />
              ) : (
                <Table>
                  <TableHead>
                    <TableRow>
                      <Th>Status</Th>
                      <Th>Total</Th>
                      <Th>Placed</Th>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {orders.data.items.map((o) => (
                      <TableRow key={o.id}>
                        <Td>
                          <StatusBadge status={o.status} />
                        </Td>
                        <Td>{formatCurrency(o.total)}</Td>
                        <Td>{formatDate(o.created_at)}</Td>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

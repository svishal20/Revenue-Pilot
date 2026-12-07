import { useState } from "react";
import { listOrders, getOrder } from "../lib/api/orders";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Select } from "../components/ui/Select";
import { StatusBadge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Modal } from "../components/ui/Modal";
import { formatCurrency, formatDateTime } from "../lib/format";
import type { OrderStatus } from "../types/api";

const STATUSES: OrderStatus[] = ["cart_abandoned", "pending", "paid", "failed", "refunded"];

export function OrdersPage() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<OrderStatus | "">("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const list = useAsync(
    () => listOrders({ page, page_size: 15, status: status || undefined }),
    [page, status]
  );
  const detail = useAsync(
    () => (selectedId ? getOrder(selectedId) : Promise.resolve(null)),
    [selectedId]
  );

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Orders</h1>
      <p className="mt-1 text-sm text-ink-muted">All orders, including line items and payment status.</p>

      <div className="mt-6 flex flex-wrap gap-3">
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as OrderStatus | "");
            setPage(1);
          }}
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </Select>
      </div>

      <div className="mt-4">
        {list.loading ? (
          <LoadingState label="Loading orders…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No orders found" description="Try a different status filter." />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Order</Th>
                  <Th>Status</Th>
                  <Th>Subtotal</Th>
                  <Th>Discount</Th>
                  <Th>Total</Th>
                  <Th>Placed</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((o) => (
                  <TableRow key={o.id} className="cursor-pointer" onClick={() => setSelectedId(o.id)}>
                    <Td className="font-mono text-xs">{o.id.slice(0, 8)}</Td>
                    <Td>
                      <StatusBadge status={o.status} />
                    </Td>
                    <Td>{formatCurrency(o.subtotal)}</Td>
                    <Td>{formatCurrency(o.discount_amount)}</Td>
                    <Td className="font-medium">{formatCurrency(o.total)}</Td>
                    <Td>{formatDateTime(o.created_at)}</Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination meta={list.data.meta} onPageChange={setPage} />
          </Card>
        )}
      </div>

      <Modal open={!!selectedId} onClose={() => setSelectedId(null)} title="Order Detail" wide>
        {detail.loading ? (
          <LoadingState label="Loading order…" />
        ) : detail.error ? (
          <ErrorState message={detail.error} onRetry={detail.retry} />
        ) : detail.data ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-xs text-ink-muted">Status</p>
                <StatusBadge status={detail.data.status} />
              </div>
              <div>
                <p className="text-xs text-ink-muted">Payment Status</p>
                <StatusBadge status={detail.data.payment_status} />
              </div>
              <div>
                <p className="text-xs text-ink-muted">Total</p>
                <p className="text-sm font-medium text-ink">{formatCurrency(detail.data.total)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Placed</p>
                <p className="text-sm font-medium text-ink">{formatDateTime(detail.data.created_at)}</p>
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-muted">Line Items</p>
              <Table>
                <TableHead>
                  <TableRow>
                    <Th>Product</Th>
                    <Th>Qty</Th>
                    <Th>Unit Price</Th>
                    <Th>Line Total</Th>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {detail.data.items.map((item) => (
                    <TableRow key={item.id}>
                      <Td>{item.product_name}</Td>
                      <Td>{item.quantity}</Td>
                      <Td>{formatCurrency(item.unit_price)}</Td>
                      <Td>{formatCurrency(item.line_total)}</Td>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

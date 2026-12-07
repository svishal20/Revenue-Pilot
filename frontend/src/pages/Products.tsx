import { useState } from "react";
import { listProducts, getProductPerformance, listRelatedProducts } from "../lib/api/products";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Input } from "../components/ui/Input";
import { Badge, StatusBadge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { Modal } from "../components/ui/Modal";
import { formatCurrency, formatNumber } from "../lib/format";
import type { ProductOut } from "../types/api";

export function ProductsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<ProductOut | null>(null);

  const list = useAsync(
    () => listProducts({ page, page_size: 15, search: search || undefined }),
    [page, search]
  );
  const performance = useAsync(
    () => (selected ? getProductPerformance(selected.id) : Promise.resolve(null)),
    [selected?.id]
  );
  const related = useAsync(
    () => (selected ? listRelatedProducts(selected.id) : Promise.resolve(null)),
    [selected?.id]
  );

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Products</h1>
      <p className="mt-1 text-sm text-ink-muted">Catalog, inventory, and performance for every product.</p>

      <div className="mt-6 flex flex-wrap gap-3">
        <Input
          placeholder="Search products…"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          className="w-full max-w-xs"
        />
      </div>

      <div className="mt-4">
        {list.loading ? (
          <LoadingState label="Loading products…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No products found" description="Try a different search term." />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Name</Th>
                  <Th>Category</Th>
                  <Th>Price</Th>
                  <Th>Inventory</Th>
                  <Th>Margin</Th>
                  <Th>Status</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((p) => (
                  <TableRow key={p.id} className="cursor-pointer" onClick={() => setSelected(p)}>
                    <Td className="font-medium">{p.name}</Td>
                    <Td className="text-ink-muted">{p.category}</Td>
                    <Td>{formatCurrency(p.price)}</Td>
                    <Td>
                      {p.inventory === 0 ? <Badge tone="danger">Out of stock</Badge> : formatNumber(p.inventory)}
                    </Td>
                    <Td>
                      <StatusBadge status={p.margin_band} />
                    </Td>
                    <Td>{p.is_active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}</Td>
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
                <p className="text-xs text-ink-muted">Price</p>
                <p className="text-sm font-medium text-ink">{formatCurrency(selected.price)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Inventory</p>
                <p className="text-sm font-medium text-ink">{formatNumber(selected.inventory)}</p>
              </div>
              <div>
                <p className="text-xs text-ink-muted">Margin Band</p>
                <StatusBadge status={selected.margin_band} />
              </div>
              <div>
                <p className="text-xs text-ink-muted">Category</p>
                <p className="text-sm font-medium text-ink">{selected.category}</p>
              </div>
            </div>

            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-muted">Performance</p>
              {performance.loading ? (
                <LoadingState label="Loading performance…" />
              ) : performance.error ? (
                <ErrorState message={performance.error} onRetry={performance.retry} />
              ) : performance.data ? (
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <div>
                    <p className="text-xs text-ink-muted">Total Revenue</p>
                    <p className="text-sm font-medium text-ink">{formatCurrency(performance.data.total_revenue)}</p>
                  </div>
                  <div>
                    <p className="text-xs text-ink-muted">Units Sold</p>
                    <p className="text-sm font-medium text-ink">{formatNumber(performance.data.total_quantity_sold)}</p>
                  </div>
                  <div>
                    <p className="text-xs text-ink-muted">Orders (30d)</p>
                    <p className="text-sm font-medium text-ink">{formatNumber(performance.data.orders_last_30_days)}</p>
                  </div>
                  <div>
                    <p className="text-xs text-ink-muted">Orders (Prior 30d)</p>
                    <p className="text-sm font-medium text-ink">{formatNumber(performance.data.orders_prior_30_days)}</p>
                  </div>
                </div>
              ) : null}
            </div>

            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-muted">Related Products</p>
              {related.loading ? (
                <LoadingState label="Loading related products…" />
              ) : related.error ? (
                <ErrorState message={related.error} onRetry={related.retry} />
              ) : !related.data || related.data.length === 0 ? (
                <EmptyState title="No related products" />
              ) : (
                <div className="flex flex-wrap gap-2">
                  {related.data.map((r, i) => (
                    <Badge key={i} tone="info">
                      {r.product.name} ({r.relation_type})
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

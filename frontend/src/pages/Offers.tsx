import { useState } from "react";
import { listOffers } from "../lib/api/offers";
import { useAsync } from "../hooks/useAsync";
import { Card } from "../components/ui/Card";
import { LoadingState } from "../components/ui/Spinner";
import { ErrorState, EmptyState } from "../components/ui/States";
import { Badge } from "../components/ui/Badge";
import { Table, TableBody, TableHead, TableRow, Th, Td } from "../components/ui/Table";
import { Pagination } from "../components/ui/Pagination";
import { formatCurrency, formatDate, titleCase } from "../lib/format";

export function OffersPage() {
  const [page, setPage] = useState(1);
  const list = useAsync(() => listOffers({ page, page_size: 15 }), [page]);

  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Offers</h1>
      <p className="mt-1 text-sm text-ink-muted">Discount codes and their usage, standalone or campaign-linked.</p>

      <div className="mt-6">
        {list.loading ? (
          <LoadingState label="Loading offers…" />
        ) : list.error ? (
          <ErrorState message={list.error} onRetry={list.retry} />
        ) : !list.data || list.data.items.length === 0 ? (
          <EmptyState title="No offers found" />
        ) : (
          <Card className="p-0">
            <Table>
              <TableHead>
                <TableRow>
                  <Th>Code</Th>
                  <Th>Discount</Th>
                  <Th>Uses</Th>
                  <Th>Expires</Th>
                  <Th>Campaign-linked</Th>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.data.items.map((o) => (
                  <TableRow key={o.id}>
                    <Td className="font-mono font-medium">{o.code}</Td>
                    <Td>
                      {titleCase(o.discount_type)}
                      {o.discount_type !== "free_shipping"
                        ? ` — ${o.discount_type === "percentage" ? `${o.discount_value}%` : formatCurrency(o.discount_value)}`
                        : ""}
                    </Td>
                    <Td>
                      {o.times_used}
                      {o.max_uses ? ` / ${o.max_uses}` : ""}
                    </Td>
                    <Td>{formatDate(o.expires_at)}</Td>
                    <Td>{o.campaign_id ? <Badge tone="info">Yes</Badge> : <Badge>No</Badge>}</Td>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination meta={list.data.meta} onPageChange={setPage} />
          </Card>
        )}
      </div>
    </div>
  );
}

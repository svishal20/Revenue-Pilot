import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { OrderDetailOut, OrderOut, OrderStatus, Page } from "../../types/api";

export interface ListOrdersParams {
  page?: number;
  page_size?: number;
  status?: OrderStatus;
  customer_id?: string;
}

export function listOrders(params?: ListOrdersParams): Promise<Page<OrderOut>> {
  return apiClient.get<Page<OrderOut>>(`/api/orders${toQueryString({ ...params })}`);
}

export function getOrder(orderId: string): Promise<OrderDetailOut> {
  return apiClient.get<OrderDetailOut>(`/api/orders/${orderId}`);
}

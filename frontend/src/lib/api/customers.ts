import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { CustomerDetailOut, CustomerSegment, OrderOut, Page } from "../../types/api";

export interface ListCustomersParams {
  page?: number;
  page_size?: number;
  search?: string;
  segment?: CustomerSegment;
}

export function listCustomers(params?: ListCustomersParams): Promise<Page<CustomerDetailOut>> {
  return apiClient.get<Page<CustomerDetailOut>>(`/api/customers${toQueryString({ ...params })}`);
}

export function getCustomer(customerId: string): Promise<CustomerDetailOut> {
  return apiClient.get<CustomerDetailOut>(`/api/customers/${customerId}`);
}

export function listCustomerOrders(
  customerId: string,
  params?: { page?: number; page_size?: number }
): Promise<Page<OrderOut>> {
  return apiClient.get<Page<OrderOut>>(`/api/customers/${customerId}/orders${toQueryString({ ...params })}`);
}

import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type {
  CustomerAnalyticsOut,
  OpportunitiesAnalyticsOut,
  OverviewOut,
  Period,
  ProductAnalyticsOut,
  RevenueAnalyticsOut,
  TrendsOut,
} from "../../types/api";

export interface PeriodParams {
  period?: Period;
  start_date?: string;
  end_date?: string;
}

function periodQuery(params?: PeriodParams): Record<string, string> {
  if (!params) return {};
  const query: Record<string, string> = {};
  if (params.period) query.period = params.period;
  if (params.start_date) query.start_date = params.start_date;
  if (params.end_date) query.end_date = params.end_date;
  return query;
}

export function getOverview(params?: PeriodParams): Promise<OverviewOut> {
  return apiClient.get<OverviewOut>(`/api/analytics/overview${toQueryString(periodQuery(params))}`);
}

export function getRevenueAnalytics(
  params?: PeriodParams & { granularity?: "day" | "week" | "month" }
): Promise<RevenueAnalyticsOut> {
  const query = { ...periodQuery(params), granularity: params?.granularity };
  return apiClient.get<RevenueAnalyticsOut>(`/api/analytics/revenue${toQueryString(query)}`);
}

export function getCustomerAnalytics(params?: PeriodParams): Promise<CustomerAnalyticsOut> {
  return apiClient.get<CustomerAnalyticsOut>(`/api/analytics/customers${toQueryString(periodQuery(params))}`);
}

export function getProductAnalytics(params?: PeriodParams & { limit?: number }): Promise<ProductAnalyticsOut> {
  const query = { ...periodQuery(params), limit: params?.limit };
  return apiClient.get<ProductAnalyticsOut>(`/api/analytics/products${toQueryString(query)}`);
}

export function getOpportunitySignals(params?: PeriodParams): Promise<OpportunitiesAnalyticsOut> {
  return apiClient.get<OpportunitiesAnalyticsOut>(`/api/analytics/opportunities${toQueryString(periodQuery(params))}`);
}

export function getTrends(
  params?: PeriodParams & { granularity?: "day" | "week" | "month" }
): Promise<TrendsOut> {
  const query = { ...periodQuery(params), granularity: params?.granularity };
  return apiClient.get<TrendsOut>(`/api/analytics/trends${toQueryString(query)}`);
}

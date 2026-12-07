import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { OpportunityOut, OpportunityPriority, OpportunityType, Page, OpportunitySummaryOut } from "../../types/api";

export interface ListOpportunitiesParams {
  page?: number;
  page_size?: number;
  type?: OpportunityType;
  status?: string;
  priority?: OpportunityPriority;
  sort_by?: "priority" | "impact" | "confidence";
}

export function listOpportunities(params?: ListOpportunitiesParams): Promise<Page<OpportunityOut>> {
  return apiClient.get<Page<OpportunityOut>>(`/api/opportunities${toQueryString({ ...params })}`);
}

export function getOpportunitySummary(): Promise<OpportunitySummaryOut> {
  return apiClient.get<OpportunitySummaryOut>("/api/opportunities/summary");
}

export function getOpportunity(opportunityId: string): Promise<OpportunityOut> {
  return apiClient.get<OpportunityOut>(`/api/opportunities/${opportunityId}`);
}

import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { CampaignOut, CampaignStatus, CampaignTargetOut, CampaignType, Page } from "../../types/api";

export interface ListCampaignsParams {
  page?: number;
  page_size?: number;
  status?: CampaignStatus;
  type?: CampaignType;
}

export function listCampaigns(params?: ListCampaignsParams): Promise<Page<CampaignOut>> {
  return apiClient.get<Page<CampaignOut>>(`/api/campaigns${toQueryString({ ...params })}`);
}

export function getCampaign(campaignId: string): Promise<CampaignOut> {
  return apiClient.get<CampaignOut>(`/api/campaigns/${campaignId}`);
}

export function listCampaignTargets(
  campaignId: string,
  params?: { page?: number; page_size?: number }
): Promise<Page<CampaignTargetOut>> {
  return apiClient.get<Page<CampaignTargetOut>>(`/api/campaigns/${campaignId}/targets${toQueryString({ ...params })}`);
}

import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { OfferOut, Page } from "../../types/api";

export function listOffers(params?: { page?: number; page_size?: number }): Promise<Page<OfferOut>> {
  return apiClient.get<Page<OfferOut>>(`/api/offers${toQueryString({ ...params })}`);
}

export function getOffer(offerId: string): Promise<OfferOut> {
  return apiClient.get<OfferOut>(`/api/offers/${offerId}`);
}

import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { Page, PaymentOut, PaymentStatus, RecoveryOpportunityOut } from "../../types/api";

export function listPayments(
  params?: { page?: number; page_size?: number; status?: PaymentStatus }
): Promise<Page<PaymentOut>> {
  return apiClient.get<Page<PaymentOut>>(`/api/payments${toQueryString({ ...params })}`);
}

export function getPayment(paymentId: string): Promise<PaymentOut> {
  return apiClient.get<PaymentOut>(`/api/payments/${paymentId}`);
}

/**
 * Ranked FAILED-payment recovery candidates (Phase 14) -- the same
 * deterministic formula the AI agent's `get_recovery_opportunities`
 * tool uses, available without AI_API_KEY configured.
 */
export function listRecoveryOpportunities(limit = 10): Promise<RecoveryOpportunityOut[]> {
  return apiClient.get<RecoveryOpportunityOut[]>(
    `/api/payments/recovery-opportunities${toQueryString({ limit })}`
  );
}

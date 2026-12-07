import { apiClient } from "../apiClient";
import type { PolicyOut, PolicySimulateRequest, PolicySimulateResponse } from "../../types/api";

export function getPolicy(): Promise<PolicyOut> {
  return apiClient.get<PolicyOut>("/api/policies");
}

export function simulatePolicy(payload: PolicySimulateRequest): Promise<PolicySimulateResponse> {
  return apiClient.post<PolicySimulateResponse>("/api/policies/simulate", payload);
}

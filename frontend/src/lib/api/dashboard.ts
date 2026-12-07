import { apiClient } from "../apiClient";
import type { DashboardSummaryOut, RevenueRecoveryMetricsOut } from "../../types/api";

export function getDashboard(): Promise<DashboardSummaryOut> {
  return apiClient.get<DashboardSummaryOut>("/api/dashboard");
}

export function getRecoveryMetrics(): Promise<RevenueRecoveryMetricsOut> {
  return apiClient.get<RevenueRecoveryMetricsOut>("/api/dashboard/recovery");
}

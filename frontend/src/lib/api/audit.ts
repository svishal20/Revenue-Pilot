import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { AuditLogOut, Page } from "../../types/api";

export function listAuditLogs(
  params?: { page?: number; page_size?: number; event_type?: string; entity_type?: string }
): Promise<Page<AuditLogOut>> {
  return apiClient.get<Page<AuditLogOut>>(`/api/audit-logs${toQueryString({ ...params })}`);
}

export function getAuditLog(logId: string): Promise<AuditLogOut> {
  return apiClient.get<AuditLogOut>(`/api/audit-logs/${logId}`);
}

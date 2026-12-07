import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type {
  ActionExecutionStatus,
  ActionOut,
  ExecutionExecuteRequest,
  ExecutionPreviewRequest,
  Page,
  PolicyActionType,
} from "../../types/api";

export function previewAction(payload: ExecutionPreviewRequest): Promise<ActionOut> {
  return apiClient.post<ActionOut>("/api/execution/preview", payload);
}

export function executeAction(payload: ExecutionExecuteRequest): Promise<ActionOut> {
  return apiClient.post<ActionOut>("/api/execution/execute", payload);
}

export interface ListActionsParams {
  page?: number;
  page_size?: number;
  status?: ActionExecutionStatus;
  action_type?: PolicyActionType;
  customer_id?: string;
}

export function listActions(params?: ListActionsParams): Promise<Page<ActionOut>> {
  return apiClient.get<Page<ActionOut>>(`/api/execution/actions${toQueryString({ ...params })}`);
}

export function getAction(actionId: string): Promise<ActionOut> {
  return apiClient.get<ActionOut>(`/api/execution/actions/${actionId}`);
}

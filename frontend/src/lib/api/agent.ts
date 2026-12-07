import { apiClient } from "../apiClient";
import { toQueryString } from "../queryString";
import type { AgentMessageOut, ChatResponseOut, Page } from "../../types/api";

export function sendChatMessage(message: string, sessionId?: string | null): Promise<ChatResponseOut> {
  return apiClient.post<ChatResponseOut>("/api/agent/chat", { message, session_id: sessionId ?? null });
}

export function listSessionMessages(
  sessionId: string,
  params?: { page?: number; page_size?: number }
): Promise<Page<AgentMessageOut>> {
  return apiClient.get<Page<AgentMessageOut>>(
    `/api/agent/sessions/${sessionId}/messages${toQueryString({ ...params })}`
  );
}

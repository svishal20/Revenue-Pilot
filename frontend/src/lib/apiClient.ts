/**
 * Central API client. Every backend call in this app goes through here
 * (see src/lib/api/*.ts for the typed, per-domain wrappers) so there is
 * one place to attach auth headers, handle the structured error
 * envelope ({ error: { code, message, request_id } }), and swap
 * transports if needed.
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

if (import.meta.env.DEV) {
  if (!import.meta.env.VITE_API_BASE_URL) {
    // Vite only reads `.env` when its dev server starts, so a file that was
    // created/edited after `npm run dev` was already running is silently
    // ignored until the process is restarted -- surface that here instead of
    // failing every request with an opaque "Something went wrong".
    // eslint-disable-next-line no-console
    console.warn(
      `[apiClient] VITE_API_BASE_URL is not set, so requests default to ${API_BASE_URL}. ` +
        "If frontend/.env sets a different value, restart `npm run dev` to pick it up.",
    );
  } else {
    // eslint-disable-next-line no-console
    console.info(`[apiClient] Using API_BASE_URL = ${API_BASE_URL}`);
  }
}

export class ApiError extends Error {
  code: string;
  requestId: string;
  status: number;

  constructor(status: number, code: string, message: string, requestId: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  authToken?: string | null;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, authToken, headers, ...rest } = options;
  const url = `${API_BASE_URL}${path}`;

  let response: Response;
  try {
    response = await fetch(url, {
      ...rest,
      headers: {
        "Content-Type": "application/json",
        ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    // fetch() throws (rather than resolving with a bad status) when the
    // request never reached a server at all -- wrong host/port, backend not
    // running, or blocked by CORS/network. Surfacing the URL we tried makes
    // that class of failure self-diagnosing instead of a generic message.
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      `Could not reach the API at ${url}. Check that the backend is running and that ` +
        "VITE_API_BASE_URL (frontend/.env) matches its host/port -- restart `npm run dev` " +
        "after editing that file, since Vite only reads it at startup.",
      "network-error",
    );
  }

  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const err = payload?.error;
    throw new ApiError(
      response.status,
      err?.code ?? "UNKNOWN_ERROR",
      err?.message ?? "Something went wrong. Please try again.",
      err?.request_id ?? "unknown",
    );
  }

  // 204 No Content etc.
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export const apiClient = {
  get: <T>(path: string, options?: RequestOptions) => request<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "POST", body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PUT", body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(path: string, options?: RequestOptions) => request<T>(path, { ...options, method: "DELETE" }),
};

export { API_BASE_URL };

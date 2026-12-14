import type {
  AuditChainVerify,
  AuditLogEntry,
  AuthResponse,
  EngagementItem,
  MetricSet,
  NGOListItem,
} from "../types/api";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";

const TOKEN_STORAGE_KEY = "csrsevikaas_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = (await res.json()) as { detail?: string };
      if (err.detail) message = err.detail;
    } catch {
      // ignore JSON parse error
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () =>
    request<{ status: string; service: string; storage_backend: string }>(
      "/health"
    ),
  login: (email: string, password: string) =>
    request<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<{ user: AuthResponse["user"]; organization: AuthResponse["organization"] }>("/api/v1/auth/me"),
  listNgos: (params?: { sector?: string; verification_status?: string }) => {
    const query = new URLSearchParams();
    if (params?.sector) query.set("sector", params.sector);
    if (params?.verification_status)
      query.set("verification_status", params.verification_status);
    const qs = query.toString();
    return request<NGOListItem[]>(`/api/v1/ngos${qs ? `?${qs}` : ""}`);
  },
  listEngagements: () => request<EngagementItem[]>("/api/v1/engagements"),
  getMetricSet: (version = "1.0.0") =>
    request<MetricSet>(`/api/v1/metrics/sets/${version}`),
  listAuditLogs: () => request<AuditLogEntry[]>("/api/v1/audit-logs"),
  verifyAuditChain: () =>
    request<AuditChainVerify>("/api/v1/audit-logs/verify"),
};

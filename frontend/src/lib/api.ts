import type {
  AuditChainVerify,
  AuditLogEntry,
  AuthResponse,
  DocumentDetail,
  DocumentReviewResult,
  DocumentReviewStatus,
  DuplicateCheckResult,
  EngagementCreatePayload,
  EngagementItem,
  EngagementStatus,
  EvidenceItem,
  MetricSet,
  MilestoneCreatePayload,
  MilestoneItem,
  MilestoneStatus,
  NGODetail,
  NGOListItem,
  NGOProfile,
  NGOProfileInput,
  NGOSearchItem,
  NGOSearchParams,
  RegisterOrgPayload,
  ReviewCreatePayload,
  ReviewItem,
  ReviewSubmitResult,
  StatusReportCreatePayload,
  StatusReportItem,
  TicketCreatePayload,
  TicketItem,
  TicketModeratePayload,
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
      const err = (await res.json()) as {
        detail?: string | Array<{ msg?: string }>;
      };
      if (typeof err.detail === "string") {
        message = err.detail;
      } else if (Array.isArray(err.detail) && err.detail.length > 0) {
        message = err.detail.map((d) => d.msg || "Validation error").join("; ");
      }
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
  registerOrg: (payload: RegisterOrgPayload) =>
    request<AuthResponse>("/api/v1/orgs/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () =>
    request<{
      user: AuthResponse["user"];
      organization: AuthResponse["organization"];
    }>("/api/v1/auth/me"),
  upsertNgoProfile: (payload: NGOProfileInput) =>
    request<NGOProfile>("/api/v1/orgs/ngo-profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  listNgos: (params?: { sector?: string; verification_status?: string }) => {
    const query = new URLSearchParams();
    if (params?.sector) query.set("sector", params.sector);
    if (params?.verification_status)
      query.set("verification_status", params.verification_status);
    const qs = query.toString();
    return request<NGOListItem[]>(`/api/v1/ngos${qs ? `?${qs}` : ""}`);
  },
  searchNgos: (params: NGOSearchParams) => {
    const query = new URLSearchParams();
    if (params.sector) query.set("sector", params.sector);
    if (params.state?.trim()) query.set("state", params.state.trim());
    if (params.district?.trim()) query.set("district", params.district.trim());
    if (params.min_budget !== undefined && !Number.isNaN(params.min_budget)) {
      query.set("min_budget", String(params.min_budget));
    }
    if (params.max_budget !== undefined && !Number.isNaN(params.max_budget)) {
      query.set("max_budget", String(params.max_budget));
    }
    if (params.verified_only) {
      query.set("verified_only", "true");
    }
    const qs = query.toString();
    return request<NGOSearchItem[]>(`/api/v1/ngos/search${qs ? `?${qs}` : ""}`);
  },
  getNgoDetail: (orgId: string) =>
    request<NGODetail>(`/api/v1/ngos/${orgId}`),
  listDocuments: () => request<DocumentDetail[]>("/api/v1/documents"),
  uploadDocument: (formData: FormData) =>
    request<DocumentDetail>("/api/v1/documents/upload", {
      method: "POST",
      body: formData,
    }),
  reviewDocument: (docId: string, reviewStatus: DocumentReviewStatus) =>
    request<DocumentReviewResult>(`/api/v1/documents/${docId}/review`, {
      method: "PATCH",
      body: JSON.stringify({ review_status: reviewStatus }),
    }),
  extractDocument: (documentId: string) =>
    request<DocumentDetail>(`/api/v1/documents/${documentId}/extract`, {
      method: "POST",
    }),
  listEngagements: () => request<EngagementItem[]>("/api/v1/engagements"),
  createEngagement: (payload: EngagementCreatePayload) =>
    request<EngagementItem>("/api/v1/engagements", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  confirmEngagement: (engagementId: string) =>
    request<EngagementItem>(`/api/v1/engagements/${engagementId}/confirm`, {
      method: "POST",
    }),
  updateEngagementStatus: (engagementId: string, status: EngagementStatus) =>
    request<EngagementItem>(`/api/v1/engagements/${engagementId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  addMilestone: (engagementId: string, payload: MilestoneCreatePayload) =>
    request<MilestoneItem>(`/api/v1/engagements/${engagementId}/milestones`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateMilestoneStatus: (milestoneId: string, status: MilestoneStatus) =>
    request<MilestoneItem>(`/api/v1/milestones/${milestoneId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  uploadEvidence: (milestoneId: string, formData: FormData) =>
    request<EvidenceItem>(`/api/v1/milestones/${milestoneId}/evidence`, {
      method: "POST",
      body: formData,
    }),
  checkEvidenceDuplicates: (evidenceId: string) =>
    request<DuplicateCheckResult>(`/api/v1/evidence/${evidenceId}/duplicates`),
  listStatusReports: (engagementId: string) =>
    request<StatusReportItem[]>(`/api/v1/engagements/${engagementId}/reports`),
  createStatusReport: (
    engagementId: string,
    payload: StatusReportCreatePayload
  ) =>
    request<StatusReportItem>(`/api/v1/engagements/${engagementId}/reports`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listEngagementReviews: (engagementId: string) =>
    request<ReviewItem[]>(`/api/v1/engagements/${engagementId}/reviews`),
  submitReview: (engagementId: string, payload: ReviewCreatePayload) =>
    request<ReviewSubmitResult>(`/api/v1/engagements/${engagementId}/reviews`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listTickets: () => request<TicketItem[]>("/api/v1/tickets"),
  createTicket: (payload: TicketCreatePayload) =>
    request<TicketItem>("/api/v1/tickets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  replyTicket: (ticketId: string, ngoPublicReply: string) =>
    request<TicketItem>(`/api/v1/tickets/${ticketId}/reply`, {
      method: "PATCH",
      body: JSON.stringify({ ngo_public_reply: ngoPublicReply }),
    }),
  moderateTicket: (ticketId: string, payload: TicketModeratePayload) =>
    request<TicketItem>(`/api/v1/tickets/${ticketId}/moderate`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getMetricSet: (version = "1.0.0") =>
    request<MetricSet>(`/api/v1/metrics/sets/${version}`),
  listAuditLogs: () => request<AuditLogEntry[]>("/api/v1/audit-logs"),
  verifyAuditChain: () =>
    request<AuditChainVerify>("/api/v1/audit-logs/verify"),
};

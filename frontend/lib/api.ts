import type {
  AgencyUpdateInput,
  AgencyWorkspace,
  AuditLogItem,
  AuthUser,
  HealthStatus,
  IntegrationItem,
  Lead,
  LeadActivity,
  LeadAnalytics,
  LeadCreateInput,
  LeadFollowUp,
  LeadListResponse,
  LeadNote,
  LeadNotificationItem,
  LeadQualification,
  LeadSourceItem,
  LeadUpdateInput,
  OutboxEventItem,
  TeamInvite,
  TeamMember,
  UserRole,
} from "./types";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const [k, ...rest] = part.trim().split("=");
    if (k === name) {
      return decodeURIComponent(rest.join("="));
    }
  }
  return null;
}

async function parseErrorDetail(response: Response): Promise<string> {
  let detail = `Request failed (${response.status})`;
  try {
    const data = await response.json();
    if (typeof data?.detail === "string") {
      detail = data.detail;
    } else if (Array.isArray(data?.detail)) {
      detail = data.detail
        .map((item: { msg?: string }) => item.msg || "Validation error")
        .join("; ");
    }
  } catch {
    // Ignore non-JSON error body
  }
  return detail;
}

async function rawFetch(path: string, init?: RequestInit): Promise<Response> {
  const method = (init?.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = readCookie("leadflow_csrf");
    if (csrf && !headers["X-CSRF-Token"]) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  return fetch(path, {
    ...init,
    method,
    headers,
    credentials: "include",
    cache: "no-store",
  });
}

let refreshingPromise: Promise<boolean> | null = null;

async function tryRefreshSession(): Promise<boolean> {
  if (refreshingPromise) return refreshingPromise;
  refreshingPromise = (async () => {
    try {
      const res = await rawFetch("/api/v1/auth/refresh", { method: "POST" });
      return res.ok;
    } catch {
      return false;
    } finally {
      refreshingPromise = null;
    }
  })();
  return refreshingPromise;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response = await rawFetch(path, init);

  const isAuthBypass =
    path.startsWith("/api/v1/auth/login") ||
    path.startsWith("/api/v1/auth/register") ||
    path.startsWith("/api/v1/auth/refresh") ||
    path.startsWith("/api/v1/auth/password-reset");

  if (response.status === 401 && !isAuthBypass) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      response = await rawFetch(path, init);
    }
  }

  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }

  return (await response.json()) as T;
}

// --- Auth & Session ---

export function getMe(): Promise<AuthUser> {
  return requestJson<AuthUser>("/api/v1/auth/me");
}

export function registerAccount(payload: {
  full_name: string;
  email: string;
  password: string;
  agency_name?: string | null;
}): Promise<AuthUser> {
  return requestJson<AuthUser>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginAccount(payload: {
  email: string;
  password: string;
}): Promise<AuthUser> {
  return requestJson<AuthUser>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutAccount(): Promise<{ detail: string }> {
  return requestJson<{ detail: string }>("/api/v1/auth/logout", {
    method: "POST",
  });
}

export function changePassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<{ detail: string }> {
  return requestJson<{ detail: string }>("/api/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function requestPasswordReset(email: string): Promise<{ detail: string }> {
  return requestJson<{ detail: string }>("/api/v1/auth/password-reset/request", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function confirmPasswordReset(payload: {
  token: string;
  new_password: string;
}): Promise<{ detail: string }> {
  return requestJson<{ detail: string }>("/api/v1/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --- Health & Workspace ---

export function getHealthStatus(): Promise<HealthStatus> {
  return requestJson<HealthStatus>("/api/v1/health");
}

export function getWorkspace(): Promise<AgencyWorkspace> {
  return requestJson<AgencyWorkspace>("/api/v1/workspace");
}

export function updateWorkspace(payload: AgencyUpdateInput): Promise<AgencyWorkspace> {
  return requestJson<AgencyWorkspace>("/api/v1/workspace", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function listLeadSources(): Promise<LeadSourceItem[]> {
  return requestJson<LeadSourceItem[]>("/api/v1/lead-sources");
}

// --- Leads & Analytics ---

export function getLeadAnalytics(params?: {
  date_from?: string;
  date_to?: string;
  source?: string;
}): Promise<LeadAnalytics> {
  const qs = new URLSearchParams();
  if (params?.date_from) qs.set("date_from", params.date_from);
  if (params?.date_to) qs.set("date_to", params.date_to);
  if (params?.source) qs.set("source", params.source);
  const query = qs.toString();
  return requestJson<LeadAnalytics>(
    `/api/v1/leads/analytics${query ? `?${query}` : ""}`
  );
}

export function listLeads(params: {
  page?: number;
  page_size?: number;
  status?: string;
  source?: string;
  priority?: string;
  search?: string;
  assigned_to_user_id?: number;
  date_from?: string;
  date_to?: string;
}): Promise<LeadListResponse> {
  const qs = new URLSearchParams();
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  if (params.status) qs.set("status", params.status);
  if (params.source) qs.set("source", params.source);
  if (params.priority) qs.set("priority", params.priority);
  if (params.search) qs.set("search", params.search);
  if (params.assigned_to_user_id !== undefined) {
    qs.set("assigned_to_user_id", String(params.assigned_to_user_id));
  }
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  const query = qs.toString();
  return requestJson<LeadListResponse>(`/api/v1/leads${query ? `?${query}` : ""}`);
}

export function getLead(leadId: number): Promise<Lead> {
  return requestJson<Lead>(`/api/v1/leads/${leadId}`);
}

export function createLead(payload: LeadCreateInput): Promise<Lead> {
  return requestJson<Lead>("/api/v1/leads", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateLead(leadId: number, payload: LeadUpdateInput): Promise<Lead> {
  return requestJson<Lead>(`/api/v1/leads/${leadId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteLead(leadId: number): Promise<{ detail: string; id: number }> {
  return requestJson<{ detail: string; id: number }>(`/api/v1/leads/${leadId}`, {
    method: "DELETE",
  });
}

export function qualifyLead(leadId: number): Promise<LeadQualification> {
  return requestJson<LeadQualification>(`/api/v1/leads/${leadId}/qualify`, {
    method: "POST",
  });
}

export function getLeadQualifications(leadId: number): Promise<LeadQualification[]> {
  return requestJson<LeadQualification[]>(`/api/v1/leads/${leadId}/qualifications`);
}

export function getLeadActivities(leadId: number): Promise<LeadActivity[]> {
  return requestJson<LeadActivity[]>(`/api/v1/leads/${leadId}/activities`);
}

export function getLeadNotifications(leadId: number): Promise<LeadNotificationItem[]> {
  return requestJson<LeadNotificationItem[]>(`/api/v1/leads/${leadId}/notifications`);
}

export function retryLeadNotification(
  leadId: number,
  notificationId: number
): Promise<LeadNotificationItem> {
  return requestJson<LeadNotificationItem>(
    `/api/v1/leads/${leadId}/notifications/${notificationId}/retry`,
    { method: "POST" }
  );
}

// --- CRM Pipeline, Ownership, Notes, Follow-ups ---

export function assignLead(
  leadId: number,
  assignedToUserId: number | null
): Promise<Lead> {
  return requestJson<Lead>(`/api/v1/leads/${leadId}/assign`, {
    method: "PATCH",
    body: JSON.stringify({ assigned_to_user_id: assignedToUserId }),
  });
}

export function listLeadNotes(leadId: number): Promise<LeadNote[]> {
  return requestJson<LeadNote[]>(`/api/v1/leads/${leadId}/notes`);
}

export function createLeadNote(leadId: number, content: string): Promise<LeadNote> {
  return requestJson<LeadNote>(`/api/v1/leads/${leadId}/notes`, {
    method: "POST",
    body: JSON.stringify({ content }),
  });
}

export function deleteLeadNote(leadId: number, noteId: number): Promise<{ detail: string }> {
  return requestJson<{ detail: string }>(`/api/v1/leads/${leadId}/notes/${noteId}`, {
    method: "DELETE",
  });
}

export function listFollowUps(params?: {
  lead_id?: number;
  reminder_status?: string;
  overdue_only?: boolean;
}): Promise<LeadFollowUp[]> {
  const qs = new URLSearchParams();
  if (params?.lead_id) qs.set("lead_id", String(params.lead_id));
  if (params?.reminder_status) qs.set("reminder_status", params.reminder_status);
  if (params?.overdue_only) qs.set("overdue_only", "true");
  const query = qs.toString();
  return requestJson<LeadFollowUp[]>(`/api/v1/follow-ups${query ? `?${query}` : ""}`);
}

export function createFollowUp(
  leadId: number,
  payload: {
    title: string;
    due_at: string;
    notes?: string | null;
    assigned_user_id?: number | null;
  }
): Promise<LeadFollowUp> {
  return requestJson<LeadFollowUp>(`/api/v1/leads/${leadId}/follow-ups`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateFollowUp(
  followUpId: number,
  payload: {
    title?: string;
    due_at?: string;
    notes?: string | null;
    reminder_status?: "PENDING" | "COMPLETED" | "CANCELLED";
    assigned_user_id?: number | null;
  }
): Promise<LeadFollowUp> {
  return requestJson<LeadFollowUp>(`/api/v1/follow-ups/${followUpId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function logManualActivity(
  leadId: number,
  payload: {
    activity_type: "CALL" | "EMAIL" | "MEETING" | "NOTE";
    description: string;
    outcome?: string | null;
  }
): Promise<LeadActivity> {
  return requestJson<LeadActivity>(`/api/v1/leads/${leadId}/activities`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --- Team ---

export function listTeamMembers(): Promise<TeamMember[]> {
  return requestJson<TeamMember[]>("/api/v1/team/members");
}

export function listTeamInvitations(): Promise<TeamInvite[]> {
  return requestJson<TeamInvite[]>("/api/v1/team/invitations");
}

export function createTeamInvitation(payload: {
  email: string;
  role: UserRole;
}): Promise<TeamInvite> {
  return requestJson<TeamInvite>("/api/v1/team/invitations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function acceptTeamInvitation(payload: {
  token: string;
  full_name: string;
  password: string;
}): Promise<AuthUser> {
  return requestJson<AuthUser>("/api/v1/team/invitations/accept", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateMemberRole(memberId: number, role: UserRole): Promise<TeamMember> {
  return requestJson<TeamMember>(`/api/v1/team/members/${memberId}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export function deactivateMember(memberId: number): Promise<TeamMember> {
  return requestJson<TeamMember>(`/api/v1/team/members/${memberId}/deactivate`, {
    method: "POST",
  });
}

// --- Integrations, Outbox & Audit Logs ---

export function listIntegrations(): Promise<IntegrationItem[]> {
  return requestJson<IntegrationItem[]>("/api/v1/integrations");
}

export function updateIntegration(
  provider: string,
  payload: {
    display_name?: string;
    config_metadata?: Record<string, unknown>;
    credentials?: Record<string, string>;
  }
): Promise<IntegrationItem> {
  return requestJson<IntegrationItem>(`/api/v1/integrations/${provider}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function verifyIntegration(provider: string): Promise<IntegrationItem> {
  return requestJson<IntegrationItem>(`/api/v1/integrations/${provider}/verify`, {
    method: "POST",
  });
}

export function disconnectIntegration(provider: string): Promise<IntegrationItem> {
  return requestJson<IntegrationItem>(`/api/v1/integrations/${provider}/disconnect`, {
    method: "POST",
  });
}

export function listOutboxEvents(status?: string): Promise<OutboxEventItem[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return requestJson<OutboxEventItem[]>(`/api/v1/outbox${qs}`);
}

export function processOutboxEvents(): Promise<{
  processed: number;
  succeeded: number;
  failed: number;
  dead_lettered: number;
}> {
  return requestJson("/api/v1/outbox/process", { method: "POST" });
}

export function retryOutboxEvent(eventId: number): Promise<OutboxEventItem> {
  return requestJson<OutboxEventItem>(`/api/v1/outbox/${eventId}/retry`, {
    method: "POST",
  });
}

export function listAuditLogs(action?: string): Promise<AuditLogItem[]> {
  const qs = action ? `?action=${encodeURIComponent(action)}` : "";
  return requestJson<AuditLogItem[]>(`/api/v1/audit-logs${qs}`);
}

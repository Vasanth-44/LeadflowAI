import type {
  Lead,
  LeadActivity,
  LeadAnalytics,
  LeadCreateInput,
  LeadListResponse,
  LeadQualification,
  LeadUpdateInput,
} from "./types";

const API_BASE_URL = (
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

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  if (!response.ok) {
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
      // Ignore JSON parse failures on error bodies
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export function getLeadAnalytics(): Promise<LeadAnalytics> {
  return requestJson<LeadAnalytics>("/api/v1/leads/analytics");
}

export function listLeads(params: {
  page?: number;
  page_size?: number;
  status?: string;
  source?: string;
  search?: string;
}): Promise<LeadListResponse> {
  const qs = new URLSearchParams();
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  if (params.status) qs.set("status", params.status);
  if (params.source) qs.set("source", params.source);
  if (params.search) qs.set("search", params.search);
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

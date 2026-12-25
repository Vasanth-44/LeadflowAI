export type LeadStatus =
  | "NEW"
  | "CONTACTED"
  | "MEETING_SCHEDULED"
  | "PROPOSAL_SENT"
  | "NEGOTIATION"
  | "WON"
  | "LOST"
  | "QUALIFIED"
  | "DISQUALIFIED"
  | "CONVERTED";

export type PriorityTier = "HOT" | "WARM" | "COLD";
export type UserRole = "OWNER" | "ADMIN" | "MEMBER";

export interface AuthUser {
  id: number;
  agency_id: number;
  agency_name: string;
  agency_slug: string;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  email_verified_at: string | null;
  created_at: string;
}

export interface SubscriptionInfo {
  plan_tier: string;
  billing_status: string;
  lead_limit: number;
  member_limit: number;
  integration_limit: number;
  enforcement_enabled: boolean;
}

export interface AgencyWorkspace {
  id: number;
  name: string;
  slug: string;
  contact_email: string | null;
  website: string | null;
  timezone: string;
  default_currency: string;
  status: string;
  created_at: string;
  updated_at: string;
  auth_mode: string;
  subscription?: SubscriptionInfo | null;
}

export interface AgencyUpdateInput {
  name?: string;
  contact_email?: string | null;
  website?: string | null;
  timezone?: string | null;
  default_currency?: string | null;
}

export interface LeadSourceItem {
  id: number;
  agency_id: number;
  name: string;
  source_key: string;
  source_type: string;
  status: string;
  config_metadata: Record<string, unknown>;
  created_at: string;
}

export interface LeadNotificationItem {
  id: number;
  lead_id: number;
  agency_id: number;
  channel: string;
  notification_type: string;
  recipient: string | null;
  status: string;
  idempotency_key: string;
  attempts: number;
  last_error: string | null;
  sent_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Lead {
  id: number;
  agency_id: number;
  source_id: number | null;
  idempotency_key: string | null;
  name: string;
  email: string | null;
  phone: string | null;
  company: string | null;
  industry: string | null;
  project_type: string | null;
  source: string;
  requirement: string;
  budget: string | number | null;
  budget_currency: string | null;
  timeline: string | null;
  additional_notes: string | null;
  status: LeadStatus | string;
  assigned_to_user_id: number | null;
  last_contacted_at: string | null;
  next_action: string | null;
  ai_status: string;
  created_at: string;
  updated_at: string;
  latest_qualification_score: number | null;
  latest_qualification_status: PriorityTier | string | null;
}

export interface LeadListResponse {
  items: Lead[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RecentActivityItem {
  id: number;
  lead_id: number;
  lead_name: string;
  activity_type: string;
  description: string;
  actor: string;
  created_at: string;
}

export interface OwnerAnalyticsItem {
  user_id: number | null;
  full_name: string;
  lead_count: number;
  won_count: number;
}

export interface LeadAnalytics {
  total_leads: number;
  qualified_leads: number;
  average_score: number | null;
  won_count: number;
  lost_count: number;
  conversion_rate: number;
  follow_ups_pending: number;
  follow_ups_completed: number;
  follow_ups_overdue: number;
  by_status: Record<string, number>;
  by_priority: Record<string, number>;
  by_source: Record<string, number>;
  score_distribution: Record<string, number>;
  owner_breakdown: OwnerAnalyticsItem[];
  recent_activities: RecentActivityItem[];
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
}

export interface GeminiAnalysis {
  industry?: string | null;
  business_type?: string | null;
  project_type?: string | null;
  budget_min?: number | null;
  budget_max?: number | null;
  budget_currency?: string | null;
  timeline?: string | null;
  urgency?: string;
  intent?: string;
  buying_signals?: string[];
  missing_information?: string[];
  summary?: string;
}

export interface ScoreFactor {
  score: number;
  max_score: number;
  reason: string;
  signal_count?: number;
}

export interface LeadQualification {
  id: number;
  lead_id: number;
  score: number;
  status: PriorityTier | string;
  summary: string;
  score_breakdown: {
    analysis?: GeminiAnalysis;
    scoring?: Record<string, ScoreFactor>;
  };
  created_at: string;
}

export interface LeadActivity {
  id: number;
  lead_id: number;
  activity_type: string;
  description: string;
  metadata: Record<string, unknown>;
  actor: string;
  created_at: string;
}

export interface LeadCreateInput {
  name: string;
  email?: string | null;
  phone?: string | null;
  company?: string | null;
  industry?: string | null;
  project_type?: string | null;
  source: string;
  requirement: string;
  budget?: number | null;
  budget_currency?: string | null;
  timeline?: string | null;
  additional_notes?: string | null;
}

export interface LeadUpdateInput {
  name?: string;
  email?: string | null;
  phone?: string | null;
  company?: string | null;
  industry?: string | null;
  project_type?: string | null;
  source?: string;
  requirement?: string;
  budget?: number | null;
  budget_currency?: string | null;
  timeline?: string | null;
  additional_notes?: string | null;
  status?: LeadStatus | string;
  assigned_to_user_id?: number | null;
  next_action?: string | null;
}

export interface TeamMember {
  id: number;
  agency_id: number;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TeamInvite {
  id: number;
  agency_id: number;
  email: string;
  role: UserRole;
  accepted_at: string | null;
  expires_at: string;
  created_at: string;
  invite_token?: string | null;
}

export interface LeadNote {
  id: number;
  lead_id: number;
  agency_id: number;
  author_user_id: number | null;
  author_name: string | null;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface LeadFollowUp {
  id: number;
  lead_id: number;
  agency_id: number;
  lead_name: string | null;
  assigned_user_id: number | null;
  assigned_user_name: string | null;
  title: string;
  due_at: string;
  reminder_status: "PENDING" | "COMPLETED" | "CANCELLED" | string;
  is_overdue: boolean;
  completed_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface IntegrationItem {
  id: number;
  agency_id: number;
  provider: string;
  display_name: string;
  config_metadata: Record<string, unknown>;
  has_credentials: boolean;
  status: string;
  last_sync_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface OutboxEventItem {
  id: number;
  agency_id: number;
  lead_id: number | null;
  event_type: string;
  idempotency_key: string;
  payload: Record<string, unknown>;
  status: string;
  attempts: number;
  max_attempts: number;
  next_attempt_at: string;
  last_error: string | null;
  processed_at: string | null;
  created_at: string;
}

export interface AuditLogItem {
  id: number;
  agency_id: number | null;
  user_id: number | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

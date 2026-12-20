export type LeadStatus =
  | "NEW"
  | "CONTACTED"
  | "QUALIFIED"
  | "DISQUALIFIED"
  | "CONVERTED";

export type PriorityTier = "HOT" | "WARM" | "COLD";

export interface Lead {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  source: string;
  requirement: string;
  budget: string | number | null;
  status: LeadStatus | string;
  created_at: string;
  updated_at: string;
}

export interface LeadListResponse {
  items: Lead[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface LeadAnalytics {
  total_leads: number;
  qualified_leads: number;
  average_score: number | null;
  by_status: Record<string, number>;
  by_priority: Record<string, number>;
  by_source: Record<string, number>;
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
  source: string;
  requirement: string;
  budget?: number | null;
}

export interface LeadUpdateInput {
  name?: string;
  email?: string | null;
  phone?: string | null;
  source?: string;
  requirement?: string;
  budget?: number | null;
  status?: LeadStatus | string;
}

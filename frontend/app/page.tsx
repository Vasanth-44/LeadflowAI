"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Flame,
  Gauge,
  Plus,
  RefreshCw,
  Snowflake,
  Sun,
  Trophy,
  Users,
} from "lucide-react";
import { PriorityBadge, SourceBadge, StatusBadge } from "@/components/Badges";
import { HorizontalBarList, SegmentedBar } from "@/components/Charts";
import { CreateLeadModal } from "@/components/CreateLeadModal";
import { ApiError, getLeadAnalytics, listLeads } from "@/lib/api";
import { formatCurrency, formatDateTime, formatShortDate } from "@/lib/format";
import type { Lead, LeadAnalytics } from "@/lib/types";

const STATUS_COLORS: Record<string, string> = {
  NEW: "bg-zinc-700",
  CONTACTED: "bg-sky-600",
  MEETING_SCHEDULED: "bg-amber-500",
  PROPOSAL_SENT: "bg-orange-500",
  NEGOTIATION: "bg-teal-600",
  WON: "bg-emerald-600",
  QUALIFIED: "bg-emerald-600",
  CONVERTED: "bg-emerald-700",
  LOST: "bg-red-500",
  DISQUALIFIED: "bg-zinc-400",
};

const SOURCE_COLORS: Record<string, string> = {
  website: "bg-zinc-800",
  hosted_form: "bg-emerald-600",
  embedded_form: "bg-teal-600",
  website_webhook: "bg-sky-600",
  telegram: "bg-amber-500",
  email: "bg-orange-500",
  webhook: "bg-zinc-600",
};

export default function OverviewPage() {
  const [analytics, setAnalytics] = useState<LeadAnalytics | null>(null);
  const [recentLeads, setRecentLeads] = useState<Lead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);

  const triggerRefresh = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [analyticsData, leadsData] = await Promise.all([
          getLeadAnalytics(),
          listLeads({ page: 1, page_size: 8 }),
        ]);
        if (cancelled) return;
        setError(null);
        setAnalytics(analyticsData);
        setRecentLeads(leadsData.items);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof ApiError
            ? err.message
            : "Unable to reach the FastAPI backend. Ensure Uvicorn is running on port 8000."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshTick]);

  const qualifiedRate =
    analytics && analytics.total_leads > 0
      ? `${Math.round((analytics.qualified_leads / analytics.total_leads) * 100)}% of total`
      : "No leads yet";

  const statusItems = analytics
    ? Object.entries(analytics.by_status).map(([key, count]) => ({
        label: key.replaceAll("_", " "),
        count,
        barClass: STATUS_COLORS[key.toUpperCase()] ?? "bg-zinc-500",
      }))
    : [];

  const sourceItems = analytics
    ? Object.entries(analytics.by_source).map(([key, count]) => ({
        label: key.replaceAll("_", " "),
        count,
        barClass: SOURCE_COLORS[key.toLowerCase()] ?? "bg-zinc-500",
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
            Workspace Overview
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            Real-time pipeline health, deterministic AI lead scoring, and upcoming follow-ups.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={triggerRefresh}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>

          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
          >
            <Plus className="h-3.5 w-3.5" />
            New Lead
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <KpiCard
          label="Total Leads"
          value={analytics ? String(analytics.total_leads) : null}
          sublabel="Workspace records"
          icon={Users}
          accent="text-zinc-900 bg-zinc-100 border-zinc-200"
        />
        <KpiCard
          label="AI Qualified"
          value={analytics ? String(analytics.qualified_leads) : null}
          sublabel={qualifiedRate}
          icon={CheckCircle2}
          accent="text-emerald-700 bg-emerald-50 border-emerald-200"
        />
        <KpiCard
          label="Average Score"
          value={
            analytics
              ? analytics.average_score !== null
                ? `${analytics.average_score}`
                : "—"
              : null
          }
          sublabel={
            analytics?.average_score !== null ? "Out of 100 pts" : "Awaiting scoring"
          }
          icon={Gauge}
          accent="text-zinc-900 bg-zinc-100 border-zinc-200"
        />
        <KpiCard
          label="Win Rate"
          value={analytics ? `${analytics.conversion_rate}%` : null}
          sublabel={analytics ? `${analytics.won_count} won / ${analytics.lost_count} lost` : "Closed outcomes"}
          icon={Trophy}
          accent="text-emerald-700 bg-emerald-50 border-emerald-200"
        />
        <KpiCard
          label="HOT / WARM / COLD"
          value={
            analytics
              ? `${analytics.by_priority.HOT ?? 0} / ${analytics.by_priority.WARM ?? 0} / ${analytics.by_priority.COLD ?? 0}`
              : null
          }
          sublabel="Priority tier split"
          icon={Flame}
          accent="text-red-700 bg-red-50 border-red-200"
        />
        <KpiCard
          label="Follow-ups"
          value={analytics ? String(analytics.follow_ups_pending) : null}
          sublabel={
            analytics && analytics.follow_ups_overdue > 0
              ? `${analytics.follow_ups_overdue} overdue`
              : "Pending tasks"
          }
          icon={CalendarClock}
          accent={
            analytics && analytics.follow_ups_overdue > 0
              ? "text-amber-800 bg-amber-50 border-amber-200"
              : "text-zinc-700 bg-zinc-100 border-zinc-200"
          }
        />
      </section>

      {/* Priority & Analytics Strip */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-zinc-950">Qualification Mix</h2>
              <p className="mt-0.5 text-xs text-zinc-500">
                Latest deterministic priority per lead
              </p>
            </div>
            <Link
              href="/analytics"
              className="inline-flex items-center gap-1 text-xs font-medium text-zinc-600 hover:text-zinc-950"
            >
              Details <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          <div className="mt-5">
            {loading && !analytics ? (
              <div className="h-16 animate-pulse rounded-lg bg-zinc-100" />
            ) : (
              <SegmentedBar
                segments={[
                  {
                    label: "HOT (80–100)",
                    count: analytics?.by_priority.HOT ?? 0,
                    colorClass: "bg-red-600",
                    textClass: "text-red-700",
                  },
                  {
                    label: "WARM (50–79)",
                    count: analytics?.by_priority.WARM ?? 0,
                    colorClass: "bg-amber-500",
                    textClass: "text-amber-700",
                  },
                  {
                    label: "COLD (0–49)",
                    count: analytics?.by_priority.COLD ?? 0,
                    colorClass: "bg-zinc-500",
                    textClass: "text-zinc-700",
                  },
                ]}
              />
            )}
          </div>

          <div className="mt-5 grid grid-cols-3 gap-2 border-t border-zinc-100 pt-4 text-xs">
            <div className="flex items-center gap-1.5 text-zinc-600">
              <Flame className="h-3.5 w-3.5 text-red-600" />
              <span>HOT: {analytics?.by_priority.HOT ?? 0}</span>
            </div>
            <div className="flex items-center gap-1.5 text-zinc-600">
              <Sun className="h-3.5 w-3.5 text-amber-600" />
              <span>WARM: {analytics?.by_priority.WARM ?? 0}</span>
            </div>
            <div className="flex items-center gap-1.5 text-zinc-600">
              <Snowflake className="h-3.5 w-3.5 text-zinc-500" />
              <span>COLD: {analytics?.by_priority.COLD ?? 0}</span>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-zinc-950">Pipeline Stages</h2>
              <p className="mt-0.5 text-xs text-zinc-500">Current sales funnel distribution</p>
            </div>
            <Link
              href="/pipeline"
              className="inline-flex items-center gap-1 text-xs font-medium text-zinc-600 hover:text-zinc-950"
            >
              Kanban <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="mt-4">
            {loading && !analytics ? (
              <div className="space-y-3">
                <div className="h-6 animate-pulse rounded bg-zinc-100" />
                <div className="h-6 animate-pulse rounded bg-zinc-100" />
              </div>
            ) : (
              <HorizontalBarList items={statusItems} emptyText="No leads recorded yet." />
            )}
          </div>
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <h2 className="text-sm font-semibold text-zinc-950">Lead Sources</h2>
          <p className="mt-0.5 text-xs text-zinc-500">Inbound capture channels</p>
          <div className="mt-4">
            {loading && !analytics ? (
              <div className="space-y-3">
                <div className="h-6 animate-pulse rounded bg-zinc-100" />
                <div className="h-6 animate-pulse rounded bg-zinc-100" />
              </div>
            ) : (
              <HorizontalBarList items={sourceItems} emptyText="No sources recorded yet." />
            )}
          </div>
        </div>
      </section>

      {/* Recent Leads + Recent Activity */}
      <section className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className="rounded-xl border border-zinc-200 bg-white shadow-2xs xl:col-span-2">
          <div className="flex items-center justify-between border-b border-zinc-100 px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold text-zinc-950">Recent Leads</h2>
              <p className="mt-0.5 text-xs text-zinc-500">
                Latest inbound prospects and AI priority classifications
              </p>
            </div>
            <Link
              href="/leads"
              className="inline-flex items-center gap-1 text-xs font-medium text-zinc-700 hover:text-zinc-950"
            >
              View all <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {loading && recentLeads.length === 0 ? (
            <div className="space-y-2 p-5">
              <div className="h-10 animate-pulse rounded-lg bg-zinc-100" />
              <div className="h-10 animate-pulse rounded-lg bg-zinc-100" />
            </div>
          ) : recentLeads.length === 0 ? (
            <div className="px-5 py-12 text-center">
              <p className="text-sm font-medium text-zinc-800">No leads in this workspace yet</p>
              <p className="mt-1 text-xs text-zinc-500">
                Create a lead manually or submit one through your hosted inquiry form.
              </p>
              <button
                type="button"
                onClick={() => setModalOpen(true)}
                className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
              >
                <Plus className="h-3.5 w-3.5" /> Create First Lead
              </button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-zinc-100 bg-zinc-50/80 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                    <th className="px-5 py-3">Lead</th>
                    <th className="px-4 py-3">Source</th>
                    <th className="px-4 py-3">Budget</th>
                    <th className="px-4 py-3">Priority</th>
                    <th className="px-4 py-3">Stage</th>
                    <th className="px-4 py-3">Created</th>
                    <th className="px-5 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {recentLeads.map((lead) => (
                    <tr key={lead.id} className="hover:bg-zinc-50/80">
                      <td className="px-5 py-3">
                        <Link
                          href={`/leads/${lead.id}`}
                          className="font-semibold text-zinc-900 hover:underline"
                        >
                          {lead.name}
                        </Link>
                        <div className="text-[11px] text-zinc-500">
                          {lead.email || lead.phone || "No contact info"}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <SourceBadge source={lead.source} />
                      </td>
                      <td className="px-4 py-3 font-mono tabular-nums text-zinc-700">
                        {formatCurrency(lead.budget)}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <PriorityBadge priority={lead.latest_qualification_status} />
                          {lead.latest_qualification_score !== null && (
                            <span className="font-mono text-[11px] font-semibold text-zinc-600 tabular-nums">
                              {lead.latest_qualification_score}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={lead.status} />
                      </td>
                      <td className="px-4 py-3 text-zinc-500">
                        {formatShortDate(lead.created_at)}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <Link
                          href={`/leads/${lead.id}`}
                          className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100"
                        >
                          Open
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-zinc-500" />
            <h2 className="text-sm font-semibold text-zinc-950">Recent Activity</h2>
          </div>
          <p className="mt-0.5 text-xs text-zinc-500">Latest PostgreSQL CRM & AI events</p>

          <div className="mt-4 space-y-3">
            {!analytics || analytics.recent_activities.length === 0 ? (
              <div className="flex h-40 items-center justify-center rounded-lg border border-dashed border-zinc-200 text-xs text-zinc-500">
                No activity recorded yet.
              </div>
            ) : (
              analytics.recent_activities.map((item) => (
                <Link
                  key={item.id}
                  href={`/leads/${item.lead_id}`}
                  className="block rounded-lg border border-zinc-200 bg-zinc-50/50 p-3 transition-colors hover:border-zinc-300 hover:bg-zinc-50"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10px] font-semibold uppercase tracking-wide text-zinc-600">
                      {item.activity_type}
                    </span>
                    <span className="text-[11px] text-zinc-400">
                      {formatDateTime(item.created_at)}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-zinc-700">{item.description}</p>
                  <div className="mt-1.5 text-[11px] font-medium text-zinc-900">
                    Lead: {item.lead_name}
                  </div>
                </Link>
              ))
            )}
          </div>
        </div>
      </section>

      <CreateLeadModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onCreated={() => triggerRefresh()}
      />
    </div>
  );
}

function KpiCard({
  label,
  value,
  sublabel,
  icon: Icon,
  accent,
}: {
  label: string;
  value: string | null;
  sublabel: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
}) {
  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 shadow-2xs">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-zinc-500">{label}</span>
        <div className={`flex h-7 w-7 items-center justify-center rounded-lg border ${accent}`}>
          <Icon className="h-3.5 w-3.5" />
        </div>
      </div>
      <div className="mt-3">
        {value === null ? (
          <div className="h-7 w-16 animate-pulse rounded bg-zinc-100" />
        ) : (
          <div className="font-mono text-2xl font-semibold tracking-tight text-zinc-950 tabular-nums">
            {value}
          </div>
        )}
      </div>
      <p className="mt-1 truncate text-[11px] text-zinc-500">{sublabel}</p>
    </div>
  );
}

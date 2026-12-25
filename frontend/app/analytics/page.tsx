"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { HorizontalBarList, SegmentedBar } from "@/components/Charts";
import { ApiError, getLeadAnalytics } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { LeadAnalytics } from "@/lib/types";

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

export default function AnalyticsPage() {
  const [analytics, setAnalytics] = useState<LeadAnalytics | null>(null);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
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
        const data = await getLeadAnalytics({
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          source: sourceFilter || undefined,
        });
        if (cancelled) return;
        setError(null);
        setAnalytics(data);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof ApiError ? err.message : "Failed to load analytics from FastAPI."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [dateFrom, dateTo, sourceFilter, refreshTick]);

  const qualificationCoverage =
    analytics && analytics.total_leads > 0
      ? `${Math.round((analytics.qualified_leads / analytics.total_leads) * 100)}%`
      : "0%";

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 lg:flex-row lg:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
            Pipeline & Conversion Analytics
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            Real PostgreSQL aggregations across leads, win rates, AI scores, follow-ups, and owners.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            aria-label="Date from"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-xs text-zinc-700"
          />
          <input
            type="date"
            aria-label="Date to"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-xs text-zinc-700"
          />
          <select
            aria-label="Filter analytics by source"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-xs text-zinc-700"
          >
            <option value="">All Sources</option>
            <option value="hosted_form">Hosted Form</option>
            <option value="embedded_form">Embedded Form</option>
            <option value="website_webhook">Website Webhook</option>
            <option value="website">Website</option>
            <option value="telegram">Telegram</option>
            <option value="email">Email</option>
          </select>
          <button
            type="button"
            onClick={triggerRefresh}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <SummaryTile label="Total Leads" value={analytics ? String(analytics.total_leads) : null} note="Filtered period" />
        <SummaryTile label="AI Coverage" value={analytics ? qualificationCoverage : null} note={`${analytics?.qualified_leads ?? 0} qualified`} />
        <SummaryTile
          label="Avg AI Score"
          value={analytics ? (analytics.average_score !== null ? `${analytics.average_score}/100` : "—") : null}
          note="Deterministic scoring"
        />
        <SummaryTile
          label="Win Rate"
          value={analytics ? `${analytics.conversion_rate}%` : null}
          note={`${analytics?.won_count ?? 0} won · ${analytics?.lost_count ?? 0} lost`}
        />
        <SummaryTile
          label="Follow-ups"
          value={analytics ? `${analytics.follow_ups_completed}/${analytics.follow_ups_pending + analytics.follow_ups_completed}` : null}
          note={analytics && analytics.follow_ups_overdue > 0 ? `${analytics.follow_ups_overdue} overdue` : "Completed vs total"}
        />
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <h2 className="text-sm font-semibold text-zinc-950">HOT / WARM / COLD Split</h2>
          <div className="mt-4">
            <SegmentedBar
              segments={[
                { label: "HOT (80–100)", count: analytics?.by_priority.HOT ?? 0, colorClass: "bg-red-600", textClass: "text-red-700" },
                { label: "WARM (50–79)", count: analytics?.by_priority.WARM ?? 0, colorClass: "bg-amber-500", textClass: "text-amber-700" },
                { label: "COLD (0–49)", count: analytics?.by_priority.COLD ?? 0, colorClass: "bg-zinc-500", textClass: "text-zinc-700" },
              ]}
            />
          </div>
          <div className="mt-6 border-t border-zinc-100 pt-5">
            <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">
              Score Bands
            </h3>
            <HorizontalBarList
              items={[
                { label: "80 – 100 pts", count: analytics?.score_distribution["80-100"] ?? 0, barClass: "bg-red-600" },
                { label: "50 – 79 pts", count: analytics?.score_distribution["50-79"] ?? 0, barClass: "bg-amber-500" },
                { label: "0 – 49 pts", count: analytics?.score_distribution["0-49"] ?? 0, barClass: "bg-zinc-500" },
              ]}
            />
          </div>
        </section>

        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <h2 className="text-sm font-semibold text-zinc-950">Sales Stage & Source Breakdown</h2>
          <div className="mt-4 grid grid-cols-1 gap-6 sm:grid-cols-2">
            <div>
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Pipeline Stages
              </h3>
              <HorizontalBarList
                items={
                  analytics
                    ? Object.entries(analytics.by_status).map(([k, count]) => ({
                        label: k.replaceAll("_", " "),
                        count,
                        barClass: STATUS_COLORS[k.toUpperCase()] ?? "bg-zinc-500",
                      }))
                    : []
                }
              />
            </div>
            <div>
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Capture Sources
              </h3>
              <HorizontalBarList
                items={
                  analytics
                    ? Object.entries(analytics.by_source).map(([k, count]) => ({
                        label: k.replaceAll("_", " "),
                        count,
                        barClass: SOURCE_COLORS[k.toLowerCase()] ?? "bg-zinc-600",
                      }))
                    : []
                }
              />
            </div>
          </div>
        </section>
      </div>

      {/* Owner Performance & Recent Activity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <h2 className="text-sm font-semibold text-zinc-950">Lead Ownership Breakdown</h2>
          <p className="mt-0.5 text-xs text-zinc-500">Assigned pipeline load per team member</p>
          <div className="mt-4 overflow-x-auto">
            {!analytics || analytics.owner_breakdown.length === 0 ? (
              <p className="text-xs text-zinc-400">No leads recorded yet.</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-zinc-100 text-[11px] font-medium uppercase text-zinc-500">
                    <th className="py-2">Owner</th>
                    <th className="py-2 text-right">Assigned Leads</th>
                    <th className="py-2 text-right">Won Deals</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {analytics.owner_breakdown.map((row) => (
                    <tr key={String(row.user_id ?? "unassigned")}>
                      <td className="py-2.5 font-medium text-zinc-900">{row.full_name}</td>
                      <td className="py-2.5 text-right font-mono tabular-nums text-zinc-700">{row.lead_count}</td>
                      <td className="py-2.5 text-right font-mono tabular-nums text-emerald-700">{row.won_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>

        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
          <h2 className="text-sm font-semibold text-zinc-950">Recent CRM Activity</h2>
          <div className="mt-4 space-y-2.5">
            {!analytics || analytics.recent_activities.length === 0 ? (
              <p className="text-xs text-zinc-400">No activity recorded yet.</p>
            ) : (
              analytics.recent_activities.map((act) => (
                <Link
                  key={act.id}
                  href={`/leads/${act.lead_id}`}
                  className="flex items-center justify-between gap-3 rounded-lg border border-zinc-200 bg-zinc-50/60 px-3 py-2 text-xs hover:bg-zinc-50"
                >
                  <div className="min-w-0">
                    <span className="font-semibold text-zinc-900">{act.lead_name}</span>
                    <p className="truncate text-zinc-600">{act.description}</p>
                  </div>
                  <span className="shrink-0 text-[11px] text-zinc-400">
                    {formatDateTime(act.created_at)}
                  </span>
                </Link>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function SummaryTile({
  label,
  value,
  note,
}: {
  label: string;
  value: string | null;
  note: string;
}) {
  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 shadow-2xs">
      <div className="text-xs font-medium text-zinc-500">{label}</div>
      {value === null ? (
        <div className="mt-2 h-7 w-16 animate-pulse rounded bg-zinc-100" />
      ) : (
        <div className="mt-2 font-mono text-2xl font-semibold text-zinc-950 tabular-nums">
          {value}
        </div>
      )}
      <div className="mt-1 text-[11px] text-zinc-500">{note}</div>
    </div>
  );
}

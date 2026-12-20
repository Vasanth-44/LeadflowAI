"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  Clock,
  History,
  Loader2,
  Mail,
  Phone,
  Sparkles,
  Trash2,
} from "lucide-react";
import { PriorityBadge, StatusBadge } from "@/components/Badges";
import {
  ApiError,
  deleteLead,
  getLead,
  getLeadActivities,
  getLeadQualifications,
  qualifyLead,
  updateLead,
} from "@/lib/api";
import type {
  Lead,
  LeadActivity,
  LeadQualification,
  LeadStatus,
} from "@/lib/types";

const LEAD_STATUSES: LeadStatus[] = [
  "NEW",
  "CONTACTED",
  "QUALIFIED",
  "CONVERTED",
  "DISQUALIFIED",
];

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatBudget(value: string | number | null): string {
  if (value === null || value === undefined || value === "") return "Not specified";
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(num);
}

const SCORING_LABELS: Record<string, string> = {
  budget_clarity: "Budget Clarity",
  buying_intent: "Buying Intent",
  urgency: "Urgency",
  requirement_clarity: "Requirement Clarity",
  buying_signals: "Buying Signals",
};

export default function LeadDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const leadId = Number(params?.id);

  const [lead, setLead] = useState<Lead | null>(null);
  const [qualifications, setQualifications] = useState<LeadQualification[]>([]);
  const [selectedQualIndex, setSelectedQualIndex] = useState(0);
  const [activities, setActivities] = useState<LeadActivity[]>([]);

  const [loading, setLoading] = useState(true);
  const [qualifying, setQualifying] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!Number.isInteger(leadId) || leadId < 1) {
      setError("Invalid lead ID.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [leadData, qualData, actData] = await Promise.all([
        getLead(leadId),
        getLeadQualifications(leadId),
        getLeadActivities(leadId),
      ]);
      setLead(leadData);
      setQualifications(qualData);
      setSelectedQualIndex(0);
      setActivities(actData);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load lead details."
      );
    } finally {
      setLoading(false);
    }
  }, [leadId]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!Number.isInteger(leadId) || leadId < 1) {
        await Promise.resolve();
        if (!cancelled) {
          setError("Invalid lead ID.");
          setLoading(false);
        }
        return;
      }
      try {
        const [leadData, qualData, actData] = await Promise.all([
          getLead(leadId),
          getLeadQualifications(leadId),
          getLeadActivities(leadId),
        ]);
        if (cancelled) return;
        setError(null);
        setLead(leadData);
        setQualifications(qualData);
        setSelectedQualIndex(0);
        setActivities(actData);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof ApiError ? err.message : "Failed to load lead details."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [leadId]);

  async function handleQualify() {
    if (!lead) return;
    setQualifying(true);
    setError(null);
    setBanner(null);
    try {
      const created = await qualifyLead(lead.id);
      setBanner(
        `AI qualification completed: ${created.status} (${created.score}/100).`
      );
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Gemini qualification failed. Please retry."
      );
    } finally {
      setQualifying(false);
    }
  }

  async function handleStatusChange(newStatus: LeadStatus) {
    if (!lead || newStatus === lead.status) return;
    setUpdatingStatus(true);
    setError(null);
    setBanner(null);
    try {
      const updated = await updateLead(lead.id, { status: newStatus });
      setLead(updated);
      const actData = await getLeadActivities(lead.id);
      setActivities(actData);
      setBanner(`Sales status updated to ${updated.status}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update failed.");
    } finally {
      setUpdatingStatus(false);
    }
  }

  async function handleDelete() {
    if (!lead) return;
    if (!window.confirm(`Delete lead "${lead.name}" permanently?`)) return;
    setDeleting(true);
    setError(null);
    try {
      await deleteLead(lead.id);
      router.push("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete lead.");
      setDeleting(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24 text-slate-400">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" />
        Loading lead details...
      </div>
    );
  }

  if (!lead) {
    return (
      <div className="space-y-4">
        <Link
          href="/"
          className="inline-flex items-center gap-2 text-sm text-indigo-400 hover:text-indigo-300"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Dashboard
        </Link>
        <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-6 text-rose-200">
          {error || "Lead not found."}
        </div>
      </div>
    );
  }

  const activeQual = qualifications[selectedQualIndex] ?? null;
  const analysis = activeQual?.score_breakdown?.analysis;
  const scoring = activeQual?.score_breakdown?.scoring;

  return (
    <div className="space-y-6">
      {/* Top Bar */}
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-5 lg:flex-row lg:items-center">
        <div className="space-y-1.5">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-400 hover:text-indigo-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Lead Pipeline
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold text-white">{lead.name}</h1>
            <StatusBadge status={lead.status} />
            {qualifications[0] && <PriorityBadge priority={qualifications[0].status} />}
          </div>
          <p className="text-xs text-slate-400">
            Lead #{lead.id} · Source: <span className="capitalize">{lead.source}</span> · Created{" "}
            {formatDate(lead.created_at)}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Update sales status"
            value={lead.status}
            disabled={updatingStatus}
            onChange={(e) => handleStatusChange(e.target.value as LeadStatus)}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none disabled:opacity-50"
          >
            {LEAD_STATUSES.map((st) => (
              <option key={st} value={st}>
                Status: {st}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={handleQualify}
            disabled={qualifying}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 hover:bg-indigo-500 disabled:opacity-60"
          >
            {qualifying ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Qualifying with Gemini...
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Qualify with Gemini AI
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleDelete}
            disabled={deleting}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 text-sm font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
          >
            <Trash2 className="h-4 w-4" />
            Delete
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}
      {banner && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300">
          {banner}
        </div>
      )}
      {qualifying && (
        <div className="rounded-xl border border-indigo-500/40 bg-indigo-500/10 px-4 py-3 text-xs text-indigo-200">
          Gemini AI extraction and deterministic Python scoring are running. Live Gemini requests can take 30–120 seconds.
        </div>
      )}

      {/* Upper Grid: Lead Info + AI Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Lead Profile */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Customer & Requirement
          </h2>

          <div className="space-y-2.5 text-sm">
            <div className="flex items-center gap-2 text-slate-300">
              <Mail className="h-4 w-4 text-slate-500" />
              <span>{lead.email || "No email provided"}</span>
            </div>
            <div className="flex items-center gap-2 text-slate-300">
              <Phone className="h-4 w-4 text-slate-500" />
              <span>{lead.phone || "No phone provided"}</span>
            </div>
            <div className="text-slate-300">
              <span className="text-slate-500">Declared Budget: </span>
              <span className="font-mono font-medium text-white">
                {formatBudget(lead.budget)}
              </span>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
            <div className="mb-1 text-xs font-medium text-slate-400">
              Customer Requirement
            </div>
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-200">
              {lead.requirement}
            </p>
          </div>
        </section>

        {/* AI Qualification Breakdown */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
              AI Qualification Breakdown
            </h2>
            {activeQual && (
              <div className="flex items-center gap-2.5">
                <PriorityBadge priority={activeQual.status} />
                <span className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 font-mono text-sm font-bold text-white">
                  {activeQual.score} / 100
                </span>
              </div>
            )}
          </div>

          {!activeQual ? (
            <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/50 p-8 text-center text-sm text-slate-400">
              This lead has not been qualified yet. Click{" "}
              <span className="font-semibold text-indigo-400">
                Qualify with Gemini AI
              </span>{" "}
              to extract structured insights and compute a deterministic score.
            </div>
          ) : (
            <div className="space-y-5">
              <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
                <div className="mb-1 text-xs font-medium text-slate-400">
                  AI Summary
                </div>
                <p className="text-sm text-slate-200">{activeQual.summary}</p>
              </div>

              {scoring && (
                <div className="space-y-3">
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Deterministic Python Score Factors
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {Object.entries(scoring).map(([key, factor]) => {
                      const pct =
                        factor.max_score > 0
                          ? Math.round((factor.score / factor.max_score) * 100)
                          : 0;
                      return (
                        <div
                          key={key}
                          className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                        >
                          <div className="flex items-center justify-between text-xs font-medium">
                            <span className="text-slate-200">
                              {SCORING_LABELS[key] ?? key}
                            </span>
                            <span className="font-mono text-indigo-300">
                              {factor.score}/{factor.max_score}
                            </span>
                          </div>
                          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                            <div
                              className="h-full rounded-full bg-indigo-500"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <p className="mt-1.5 text-xs text-slate-400">
                            {factor.reason}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {analysis && (
                <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4 sm:grid-cols-2">
                  <div className="space-y-1.5 text-xs text-slate-300">
                    <div>
                      <span className="text-slate-500">Industry: </span>
                      {analysis.industry || "—"}
                    </div>
                    <div>
                      <span className="text-slate-500">Business Type: </span>
                      {analysis.business_type || "—"}
                    </div>
                    <div>
                      <span className="text-slate-500">Project Type: </span>
                      {analysis.project_type || "—"}
                    </div>
                    <div>
                      <span className="text-slate-500">Timeline: </span>
                      {analysis.timeline || "—"}
                    </div>
                    <div>
                      <span className="text-slate-500">Urgency / Intent: </span>
                      <span className="capitalize">
                        {analysis.urgency || "unknown"}
                      </span>{" "}
                      · {analysis.intent || "unknown"}
                    </div>
                  </div>

                  <div className="space-y-2.5 text-xs">
                    <div>
                      <div className="mb-1 text-slate-400">Buying Signals</div>
                      <div className="flex flex-wrap gap-1.5">
                        {analysis.buying_signals?.length ? (
                          analysis.buying_signals.map((sig, i) => (
                            <span
                              key={i}
                              className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300"
                            >
                              {sig}
                            </span>
                          ))
                        ) : (
                          <span className="text-slate-500">None detected</span>
                        )}
                      </div>
                    </div>

                    <div>
                      <div className="mb-1 text-slate-400">Missing Information</div>
                      <div className="flex flex-wrap gap-1.5">
                        {analysis.missing_information?.length ? (
                          analysis.missing_information.map((item, i) => (
                            <span
                              key={i}
                              className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-amber-300"
                            >
                              {item}
                            </span>
                          ))
                        ) : (
                          <span className="text-slate-500">None</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {/* Lower Grid: Qualification History + Activity Timeline */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Qualification History */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="mb-4 flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-400">
            <History className="h-4 w-4 text-indigo-400" />
            Qualification History ({qualifications.length})
          </div>
          {qualifications.length === 0 ? (
            <p className="text-sm text-slate-500">No qualification runs recorded.</p>
          ) : (
            <div className="space-y-3">
              {qualifications.map((q, idx) => (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => setSelectedQualIndex(idx)}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    idx === selectedQualIndex
                      ? "border-indigo-500 bg-indigo-950/30"
                      : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={q.status} />
                      <span className="font-mono text-xs font-semibold text-white">
                        {q.score}/100
                      </span>
                    </div>
                    <span className="text-xs text-slate-400">
                      {formatDate(q.created_at)}
                    </span>
                  </div>
                  <p className="mt-2 line-clamp-2 text-xs text-slate-300">
                    {q.summary}
                  </p>
                </button>
              ))}
            </div>
          )}
        </section>

        {/* Activity Timeline */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="mb-4 flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-400">
            <Clock className="h-4 w-4 text-cyan-400" />
            Activity Timeline ({activities.length})
          </div>
          {activities.length === 0 ? (
            <p className="text-sm text-slate-500">No activities recorded.</p>
          ) : (
            <ol className="relative ml-2 space-y-4 border-l border-slate-800 pl-5">
              {activities.map((act) => (
                <li key={act.id} className="relative">
                  <span className="absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-slate-950 bg-indigo-500" />
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-xs font-semibold text-indigo-300">
                      {act.activity_type}
                    </span>
                    <span className="text-xs text-slate-400">
                      {formatDate(act.created_at)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-sm text-slate-200">{act.description}</p>
                  <div className="mt-1 text-xs text-slate-500">
                    Actor: <span className="text-slate-300">{act.actor}</span>
                    {Object.keys(act.metadata ?? {}).length > 0 && (
                      <span className="ml-2 font-mono text-[11px] text-slate-400">
                        {JSON.stringify(act.metadata)}
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>
    </div>
  );
}

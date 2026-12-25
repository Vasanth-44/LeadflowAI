"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  Building2,
  CalendarClock,
  CheckCircle2,
  Clock,
  Cpu,
  History,
  Loader2,
  Mail,
  MailCheck,
  MessageSquarePlus,
  Phone,
  PhoneCall,
  RefreshCw,
  Trash2,
  UserCheck,
} from "lucide-react";
import { useAuth } from "@/components/AppShell";
import { PriorityBadge, SourceBadge, StatusBadge } from "@/components/Badges";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import {
  ApiError,
  assignLead,
  createFollowUp,
  createLeadNote,
  deleteLead,
  deleteLeadNote,
  getLead,
  getLeadActivities,
  getLeadNotifications,
  getLeadQualifications,
  listFollowUps,
  listLeadNotes,
  listTeamMembers,
  logManualActivity,
  qualifyLead,
  retryLeadNotification,
  updateFollowUp,
  updateLead,
} from "@/lib/api";
import { formatAnalysisBudget, formatCurrency, formatDateTime } from "@/lib/format";
import type {
  Lead,
  LeadActivity,
  LeadFollowUp,
  LeadNote,
  LeadNotificationItem,
  LeadQualification,
  LeadStatus,
  TeamMember,
} from "@/lib/types";

const LEAD_STATUSES: LeadStatus[] = [
  "NEW",
  "CONTACTED",
  "MEETING_SCHEDULED",
  "PROPOSAL_SENT",
  "NEGOTIATION",
  "WON",
  "LOST",
  "QUALIFIED",
  "CONVERTED",
  "DISQUALIFIED",
];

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
  const { user } = useAuth();
  const canDelete = user?.role === "OWNER" || user?.role === "ADMIN";
  const leadId = Number(params?.id);

  const [lead, setLead] = useState<Lead | null>(null);
  const [qualifications, setQualifications] = useState<LeadQualification[]>([]);
  const [selectedQualIndex, setSelectedQualIndex] = useState(0);
  const [activities, setActivities] = useState<LeadActivity[]>([]);
  const [notifications, setNotifications] = useState<LeadNotificationItem[]>([]);
  const [notes, setNotes] = useState<LeadNote[]>([]);
  const [followUps, setFollowUps] = useState<LeadFollowUp[]>([]);
  const [members, setMembers] = useState<TeamMember[]>([]);

  const [loading, setLoading] = useState(true);
  const [qualifying, setQualifying] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [assigning, setAssigning] = useState(false);
  const [retryingNotifId, setRetryingNotifId] = useState<number | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  // CRM inline forms
  const [noteInput, setNoteInput] = useState("");
  const [savingNote, setSavingNote] = useState(false);
  const [fuTitle, setFuTitle] = useState("");
  const [fuDue, setFuDue] = useState("");
  const [savingFu, setSavingFu] = useState(false);
  const [actType, setActType] = useState<"CALL" | "EMAIL" | "MEETING" | "NOTE">("CALL");
  const [actDesc, setActDesc] = useState("");
  const [actOutcome, setActOutcome] = useState("");
  const [savingAct, setSavingAct] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!Number.isInteger(leadId) || leadId < 1) {
        if (!cancelled) {
          setError("Invalid lead ID.");
          setLoading(false);
        }
        return;
      }
      try {
        const [
          leadData,
          qualData,
          actData,
          notifData,
          notesData,
          fuData,
          teamData,
        ] = await Promise.all([
          getLead(leadId),
          getLeadQualifications(leadId),
          getLeadActivities(leadId),
          getLeadNotifications(leadId),
          listLeadNotes(leadId),
          listFollowUps({ lead_id: leadId }),
          listTeamMembers(),
        ]);
        if (cancelled) return;
        setError(null);
        setLead(leadData);
        setQualifications(qualData);
        setSelectedQualIndex(0);
        setActivities(actData);
        setNotifications(notifData);
        setNotes(notesData);
        setFollowUps(fuData);
        setMembers(teamData);
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : "Failed to load lead details.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [leadId, refreshTick]);

  async function handleQualify() {
    if (!lead || qualifying) return;
    setQualifying(true);
    setError(null);
    setBanner(null);
    try {
      const qual = await qualifyLead(lead.id);
      setBanner(`AI qualification completed: ${qual.status} (${qual.score}/100).`);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "AI qualification could not be completed. Check GEMINI_API_KEY configuration."
      );
      setRefreshTick((t) => t + 1);
    } finally {
      setQualifying(false);
    }
  }

  async function handleStatusChange(newStatus: LeadStatus) {
    if (!lead || updatingStatus || lead.status === newStatus) return;
    setUpdatingStatus(true);
    setError(null);
    setBanner(null);
    try {
      const updated = await updateLead(lead.id, { status: newStatus });
      setLead(updated);
      setBanner(`Pipeline stage changed to ${newStatus}.`);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update lead stage.");
    } finally {
      setUpdatingStatus(false);
    }
  }

  async function handleAssignChange(rawVal: string) {
    if (!lead || assigning) return;
    const assignedId = rawVal ? Number(rawVal) : null;
    setAssigning(true);
    setError(null);
    try {
      const updated = await assignLead(lead.id, assignedId);
      setLead(updated);
      setBanner("Lead ownership updated.");
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to assign lead.");
    } finally {
      setAssigning(false);
    }
  }

  async function handleAddNote(e: React.FormEvent) {
    e.preventDefault();
    if (!lead || !noteInput.trim() || savingNote) return;
    setSavingNote(true);
    setError(null);
    try {
      await createLeadNote(lead.id, noteInput.trim());
      setNoteInput("");
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save note.");
    } finally {
      setSavingNote(false);
    }
  }

  async function handleAddFollowUp(e: React.FormEvent) {
    e.preventDefault();
    if (!lead || !fuTitle.trim() || !fuDue || savingFu) return;
    setSavingFu(true);
    setError(null);
    try {
      await createFollowUp(lead.id, {
        title: fuTitle.trim(),
        due_at: new Date(fuDue).toISOString(),
        assigned_user_id: lead.assigned_to_user_id,
      });
      setFuTitle("");
      setFuDue("");
      setBanner("Follow-up reminder scheduled.");
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to schedule follow-up.");
    } finally {
      setSavingFu(false);
    }
  }

  async function handleLogActivity(e: React.FormEvent) {
    e.preventDefault();
    if (!lead || !actDesc.trim() || savingAct) return;
    setSavingAct(true);
    setError(null);
    try {
      await logManualActivity(lead.id, {
        activity_type: actType,
        description: actDesc.trim(),
        outcome: actOutcome.trim() || null,
      });
      setActDesc("");
      setActOutcome("");
      setBanner(`Logged ${actType} activity.`);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to log activity.");
    } finally {
      setSavingAct(false);
    }
  }

  async function handleRetryNotification(notificationId: number) {
    if (!lead || retryingNotifId !== null) return;
    setRetryingNotifId(notificationId);
    setError(null);
    try {
      const updated = await retryLeadNotification(lead.id, notificationId);
      setBanner(`Notification delivery status: ${updated.status}`);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Notification retry failed.");
    } finally {
      setRetryingNotifId(null);
    }
  }

  async function handleDelete() {
    if (!lead || deleting) return;
    setDeleting(true);
    try {
      await deleteLead(lead.id);
      router.push("/leads");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete lead.");
      setDeleting(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-40 animate-pulse rounded bg-zinc-200" />
        <div className="h-44 animate-pulse rounded-xl bg-zinc-200" />
      </div>
    );
  }

  if (!lead) {
    return (
      <div className="space-y-4">
        <Link
          href="/leads"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-600 hover:text-zinc-950"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Leads
        </Link>
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
          {error || "Lead could not be found."}
        </div>
      </div>
    );
  }

  const activeQual = qualifications[selectedQualIndex] ?? null;
  const analysis = activeQual?.score_breakdown?.analysis;
  const scoring = activeQual?.score_breakdown?.scoring;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 lg:flex-row lg:items-start">
        <div>
          <Link
            href="/leads"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-500 hover:text-zinc-950"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Leads
          </Link>

          <div className="mt-2.5 flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-950">{lead.name}</h1>
            <PriorityBadge priority={activeQual?.status ?? lead.latest_qualification_status} />
            <StatusBadge status={lead.status} />
            <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-[10px] text-zinc-600">
              AI: {lead.ai_status}
            </span>
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs text-zinc-500">
            {lead.company && (
              <span className="inline-flex items-center gap-1.5 text-zinc-700">
                <Building2 className="h-3.5 w-3.5 text-zinc-400" />
                {lead.company}
              </span>
            )}
            <span className="inline-flex items-center gap-1.5">
              <Mail className="h-3.5 w-3.5 text-zinc-400" />
              {lead.email || "No email provided"}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Phone className="h-3.5 w-3.5 text-zinc-400" />
              {lead.phone || "No phone provided"}
            </span>
            <SourceBadge source={lead.source} />
            <span>Created {formatDateTime(lead.created_at)}</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5">
            <UserCheck className="h-3.5 w-3.5 text-zinc-400" />
            <select
              aria-label="Assign lead owner"
              disabled={assigning}
              value={lead.assigned_to_user_id ? String(lead.assigned_to_user_id) : ""}
              onChange={(e) => void handleAssignChange(e.target.value)}
              className="bg-transparent text-xs font-medium text-zinc-800 focus:outline-none"
            >
              <option value="">Unassigned</option>
              {members.filter((m) => m.is_active).map((m) => (
                <option key={m.id} value={String(m.id)}>
                  {m.full_name}
                </option>
              ))}
            </select>
          </div>

          <select
            aria-label="Pipeline Stage"
            disabled={updatingStatus}
            value={lead.status}
            onChange={(e) => void handleStatusChange(e.target.value as LeadStatus)}
            className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-800 focus:border-zinc-900 focus:outline-none"
          >
            {LEAD_STATUSES.map((st) => (
              <option key={st} value={st}>
                Stage: {st.replaceAll("_", " ")}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={qualifying}
            onClick={() => void handleQualify()}
            className="inline-flex items-center gap-2 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-60"
          >
            {qualifying ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Cpu className="h-3.5 w-3.5" />
            )}
            {qualifying ? "Qualifying..." : qualifications.length > 0 ? "Re-run AI Score" : "Run AI Qualification"}
          </button>

          {canDelete && (
            <button
              type="button"
              onClick={() => setConfirmOpen(true)}
              aria-label="Delete lead"
              className="rounded-lg border border-zinc-200 bg-white p-2 text-zinc-400 hover:border-red-200 hover:bg-red-50 hover:text-red-600"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {banner && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {banner}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left 2 Columns */}
        <div className="space-y-6 lg:col-span-2">
          {/* Inquiry Overview */}
          <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 pb-3.5">
              <h2 className="text-sm font-semibold text-zinc-950">Inquiry Context</h2>
              <div className="font-mono text-xs text-zinc-600">
                Budget:{" "}
                <span className="font-semibold text-zinc-950">
                  {formatCurrency(lead.budget)}
                </span>{" "}
                ({lead.budget_currency || "INR"})
              </div>
            </div>
            <p className="mt-4 whitespace-pre-wrap text-sm leading-relaxed text-zinc-800">
              {lead.requirement}
            </p>
            {lead.additional_notes && (
              <div className="mt-3 rounded-lg border border-zinc-200 bg-zinc-50 px-3.5 py-2.5 text-xs text-zinc-700">
                <span className="font-semibold text-zinc-900">Additional Notes: </span>
                {lead.additional_notes}
              </div>
            )}
            <div className="mt-4 flex flex-wrap gap-4 border-t border-zinc-100 pt-3 text-xs text-zinc-500">
              {lead.timeline && <span>Timeline: <strong className="text-zinc-800">{lead.timeline}</strong></span>}
              {lead.project_type && <span>Project: <strong className="text-zinc-800">{lead.project_type}</strong></span>}
              {lead.last_contacted_at && (
                <span>Last Contacted: <strong className="text-zinc-800">{formatDateTime(lead.last_contacted_at)}</strong></span>
              )}
            </div>
          </section>

          {/* AI Analysis + Deterministic Scoring */}
          <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-100 pb-3.5">
              <div>
                <h2 className="text-sm font-semibold text-zinc-950">
                  AI Extraction & Deterministic Score
                </h2>
                <p className="mt-0.5 text-xs text-zinc-500">
                  Gemini structures intent & signals; Python computes the 100-point score.
                </p>
              </div>
              {activeQual && (
                <div className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-1.5">
                  <span className="font-mono text-lg font-bold text-zinc-950 tabular-nums">
                    {activeQual.score}
                  </span>
                  <span className="text-xs text-zinc-400">/ 100</span>
                  <PriorityBadge priority={activeQual.status} />
                </div>
              )}
            </div>

            {!activeQual ? (
              <div className="py-10 text-center">
                <p className="text-sm font-medium text-zinc-800">Not qualified yet</p>
                <p className="mt-1 text-xs text-zinc-500">
                  Click &ldquo;Run AI Qualification&rdquo; to extract signals and calculate priority.
                </p>
              </div>
            ) : (
              <div className="mt-4 space-y-5">
                {qualifications.length > 1 && (
                  <div className="flex items-center gap-2 text-xs">
                    <span className="text-zinc-500">Run History:</span>
                    <select
                      value={selectedQualIndex}
                      onChange={(e) => setSelectedQualIndex(Number(e.target.value))}
                      className="rounded border border-zinc-200 bg-white px-2 py-1 text-xs text-zinc-800"
                    >
                      {qualifications.map((q, idx) => (
                        <option key={q.id} value={idx}>
                          #{qualifications.length - idx} — {q.status} ({q.score}/100) · {formatDateTime(q.created_at)}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3.5 text-xs leading-relaxed text-zinc-800">
                  {activeQual.summary}
                </div>

                {scoring && (
                  <div className="space-y-2.5">
                    {Object.entries(scoring).map(([key, factor]) => {
                      const pct = Math.round((factor.score / factor.max_score) * 100);
                      return (
                        <div key={key} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-medium text-zinc-800">
                              {SCORING_LABELS[key] ?? key}
                            </span>
                            <span className="font-mono font-semibold text-zinc-900 tabular-nums">
                              {factor.score} / {factor.max_score}
                            </span>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
                            <div
                              className="h-full rounded-full bg-zinc-900"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <p className="text-[11px] text-zinc-500">{factor.reason}</p>
                        </div>
                      );
                    })}
                  </div>
                )}

                {analysis && (
                  <div className="grid grid-cols-2 gap-3 border-t border-zinc-100 pt-4 text-xs sm:grid-cols-3">
                    <Fact label="Industry" value={analysis.industry || "Not specified"} />
                    <Fact label="Intent" value={analysis.intent?.replaceAll("_", " ") || "Unknown"} />
                    <Fact label="Urgency" value={analysis.urgency || "Unknown"} />
                    <Fact
                      label="Extracted Budget"
                      value={formatAnalysisBudget(analysis.budget_min, analysis.budget_max, analysis.budget_currency)}
                    />
                    <Fact label="Timeline" value={analysis.timeline || "Not mentioned"} />
                    <Fact label="Business Type" value={analysis.business_type || "Not specified"} />
                  </div>
                )}
              </div>
            )}
          </section>

          {/* Internal Notes + Follow-ups */}
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            {/* Internal Notes */}
            <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
              <div className="flex items-center gap-2 border-b border-zinc-100 pb-3">
                <MessageSquarePlus className="h-4 w-4 text-zinc-500" />
                <h2 className="text-sm font-semibold text-zinc-950">Internal Team Notes</h2>
              </div>

              <form onSubmit={handleAddNote} className="mt-3 space-y-2">
                <textarea
                  rows={2}
                  value={noteInput}
                  onChange={(e) => setNoteInput(e.target.value)}
                  placeholder="Add an internal deal note (visible only to your team)..."
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={savingNote || !noteInput.trim()}
                  className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
                >
                  {savingNote ? "Saving..." : "Save Note"}
                </button>
              </form>

              <div className="mt-4 space-y-2.5">
                {notes.length === 0 ? (
                  <p className="text-xs text-zinc-400">No internal notes yet.</p>
                ) : (
                  notes.map((n) => (
                    <div key={n.id} className="rounded-lg border border-zinc-200 bg-zinc-50/70 p-3 text-xs">
                      <div className="flex items-center justify-between gap-2 text-[11px] text-zinc-500">
                        <span className="font-semibold text-zinc-800">
                          {n.author_name || "Team Member"}
                        </span>
                        <div className="flex items-center gap-2">
                          <span>{formatDateTime(n.created_at)}</span>
                          {canDelete && (
                            <button
                              type="button"
                              onClick={() => void deleteLeadNote(lead.id, n.id).then(() => setRefreshTick((t) => t + 1))}
                              className="text-zinc-400 hover:text-red-600"
                              aria-label="Delete note"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          )}
                        </div>
                      </div>
                      <p className="mt-1 whitespace-pre-wrap text-zinc-800">{n.content}</p>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* Follow-up Reminders */}
            <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
              <div className="flex items-center gap-2 border-b border-zinc-100 pb-3">
                <CalendarClock className="h-4 w-4 text-zinc-500" />
                <h2 className="text-sm font-semibold text-zinc-950">Follow-up Tasks</h2>
              </div>

              <form onSubmit={handleAddFollowUp} className="mt-3 space-y-2">
                <input
                  type="text"
                  value={fuTitle}
                  onChange={(e) => setFuTitle(e.target.value)}
                  placeholder="Next action (e.g. Send SLA proposal)"
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
                />
                <div className="flex gap-2">
                  <input
                    type="datetime-local"
                    value={fuDue}
                    onChange={(e) => setFuDue(e.target.value)}
                    className="flex-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={savingFu || !fuTitle.trim() || !fuDue}
                    className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
                  >
                    Schedule
                  </button>
                </div>
              </form>

              <div className="mt-4 space-y-2">
                {followUps.length === 0 ? (
                  <p className="text-xs text-zinc-400">No follow-ups scheduled.</p>
                ) : (
                  followUps.map((fu) => (
                    <div key={fu.id} className="flex items-center justify-between gap-2 rounded-lg border border-zinc-200 bg-zinc-50/70 p-2.5 text-xs">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 font-medium text-zinc-900">
                          <span className="truncate">{fu.title}</span>
                          {fu.is_overdue && (
                            <span className="rounded bg-red-100 px-1.5 py-0.5 text-[9px] font-bold text-red-700">
                              OVERDUE
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-zinc-500">{formatDateTime(fu.due_at)}</div>
                      </div>
                      {fu.reminder_status === "PENDING" ? (
                        <button
                          type="button"
                          onClick={() =>
                            void updateFollowUp(fu.id, { reminder_status: "COMPLETED" }).then(() =>
                              setRefreshTick((t) => t + 1)
                            )
                          }
                          className="shrink-0 rounded border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-700 hover:bg-emerald-50 hover:text-emerald-700"
                        >
                          Done
                        </button>
                      ) : (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                      )}
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-6">
          {/* Manual Activity Logger */}
          <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center gap-2 border-b border-zinc-100 pb-3">
              <PhoneCall className="h-4 w-4 text-zinc-500" />
              <h2 className="text-sm font-semibold text-zinc-950">Log Outreach Activity</h2>
            </div>
            <form onSubmit={handleLogActivity} className="mt-3 space-y-2.5">
              <select
                value={actType}
                onChange={(e) => setActType(e.target.value as "CALL" | "EMAIL" | "MEETING" | "NOTE")}
                className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-xs text-zinc-800"
              >
                <option value="CALL">Phone Call</option>
                <option value="EMAIL">Email Outreach</option>
                <option value="MEETING">Discovery Meeting</option>
                <option value="NOTE">General Note</option>
              </select>
              <textarea
                rows={2}
                value={actDesc}
                onChange={(e) => setActDesc(e.target.value)}
                placeholder="Summary of conversation..."
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
              />
              <input
                type="text"
                value={actOutcome}
                onChange={(e) => setActOutcome(e.target.value)}
                placeholder="Outcome (optional, e.g. Requested proposal)"
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
              />
              <button
                type="submit"
                disabled={savingAct || !actDesc.trim()}
                className="w-full rounded-lg bg-zinc-900 px-3 py-2 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
              >
                {savingAct ? "Logging..." : "Log Activity"}
              </button>
            </form>
          </section>

          {/* Email Notification Delivery */}
          <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center gap-2 border-b border-zinc-100 pb-3">
              <MailCheck className="h-4 w-4 text-zinc-500" />
              <h2 className="text-sm font-semibold text-zinc-950">Email Notifications</h2>
            </div>

            {notifications.length === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">
                No confirmation email delivery attempts recorded yet.
              </p>
            ) : (
              <div className="mt-3 space-y-2.5">
                {notifications.map((n) => (
                  <div key={n.id} className="rounded-lg border border-zinc-200 bg-zinc-50/70 p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] font-semibold text-zinc-800">
                        {n.notification_type}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          n.status === "SENT"
                            ? "bg-emerald-50 text-emerald-700"
                            : n.status === "FAILED"
                              ? "bg-red-50 text-red-700"
                              : "bg-amber-50 text-amber-800"
                        }`}
                      >
                        {n.status}
                      </span>
                    </div>
                    <div className="mt-1 truncate text-[11px] text-zinc-600">
                      To: {n.recipient || "—"} · Attempts: {n.attempts}
                    </div>
                    {n.last_error && (
                      <div className="mt-1 text-[11px] text-red-600">{n.last_error}</div>
                    )}
                    {n.status !== "SENT" && (
                      <button
                        type="button"
                        disabled={retryingNotifId === n.id}
                        onClick={() => void handleRetryNotification(n.id)}
                        className="mt-2 inline-flex items-center gap-1 rounded border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-800 hover:bg-zinc-100 disabled:opacity-50"
                      >
                        <RefreshCw className={`h-3 w-3 ${retryingNotifId === n.id ? "animate-spin" : ""}`} />
                        Retry SMTP Send
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Activity Timeline */}
          <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between border-b border-zinc-100 pb-3">
              <div className="flex items-center gap-2">
                <History className="h-4 w-4 text-zinc-500" />
                <h2 className="text-sm font-semibold text-zinc-950">Activity Timeline</h2>
              </div>
              <span className="font-mono text-[11px] text-zinc-500">{activities.length}</span>
            </div>

            <div className="mt-4 space-y-3">
              {activities.map((act) => (
                <div key={act.id} className="border-l-2 border-zinc-200 pl-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[10px] font-semibold text-zinc-700">
                      {act.activity_type}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[10px] text-zinc-400">
                      <Clock className="h-3 w-3" />
                      {formatDateTime(act.created_at)}
                    </span>
                  </div>
                  <p className="mt-1 text-zinc-700">{act.description}</p>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        title="Delete Lead"
        description={`Permanently delete "${lead.name}" and all associated CRM records?`}
        confirmLabel="Delete Lead"
        loading={deleting}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={handleDelete}
      />
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-zinc-200 bg-zinc-50/60 p-2.5">
      <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
        {label}
      </div>
      <div className="mt-1 font-medium capitalize text-zinc-900">{value}</div>
    </div>
  );
}

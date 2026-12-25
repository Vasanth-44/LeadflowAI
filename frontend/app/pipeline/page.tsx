"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, ArrowUpRight, UserCheck } from "lucide-react";
import { PriorityBadge } from "@/components/Badges";
import { ApiError, listLeads, listTeamMembers, updateLead } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import type { Lead, LeadStatus, TeamMember } from "@/lib/types";

const PIPELINE_STAGES: { key: LeadStatus; label: string; dot: string }[] = [
  { key: "NEW", label: "New", dot: "bg-zinc-500" },
  { key: "CONTACTED", label: "Contacted", dot: "bg-sky-600" },
  { key: "MEETING_SCHEDULED", label: "Meeting Scheduled", dot: "bg-amber-500" },
  { key: "PROPOSAL_SENT", label: "Proposal Sent", dot: "bg-orange-500" },
  { key: "NEGOTIATION", label: "Negotiation", dot: "bg-teal-600" },
  { key: "WON", label: "Won", dot: "bg-emerald-600" },
  { key: "LOST", label: "Lost", dot: "bg-red-600" },
];

export default function PipelinePage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [draggingId, setDraggingId] = useState<number | null>(null);
  const [movingId, setMovingId] = useState<number | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [leadRes, teamRes] = await Promise.all([
        listLeads({ page: 1, page_size: 100 }),
        listTeamMembers(),
      ]);
      setLeads(leadRes.items);
      setMembers(teamRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load pipeline.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [leadRes, teamRes] = await Promise.all([
          listLeads({ page: 1, page_size: 100 }),
          listTeamMembers(),
        ]);
        if (cancelled) return;
        setLeads(leadRes.items);
        setMembers(teamRes);
        setError(null);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load pipeline.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function moveLeadToStage(leadId: number, stage: LeadStatus) {
    const existing = leads.find((l) => l.id === leadId);
    if (!existing || existing.status === stage) return;
    setMovingId(leadId);
    setLeads((prev) => prev.map((l) => (l.id === leadId ? { ...l, status: stage } : l)));
    try {
      const updated = await updateLead(leadId, { status: stage });
      setLeads((prev) => prev.map((l) => (l.id === leadId ? updated : l)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update pipeline stage.");
      void loadData();
    } finally {
      setMovingId(null);
    }
  }

  function normalizeStage(rawStatus: string): LeadStatus {
    if (rawStatus === "QUALIFIED") return "CONTACTED";
    if (rawStatus === "CONVERTED") return "WON";
    if (rawStatus === "DISQUALIFIED") return "LOST";
    return rawStatus as LeadStatus;
  }

  const memberNameById = new Map(members.map((m) => [m.id, m.full_name]));

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">Sales Pipeline</h1>
          <p className="mt-1 text-sm text-zinc-500">
            Drag and drop lead cards or choose a stage to update deal progression.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadData()}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Board
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="flex gap-4 overflow-x-auto pb-4">
        {PIPELINE_STAGES.map((stage) => {
          const cards = leads.filter((l) => normalizeStage(l.status) === stage.key);
          return (
            <div
              key={stage.key}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => {
                if (draggingId !== null) {
                  void moveLeadToStage(draggingId, stage.key);
                  setDraggingId(null);
                }
              }}
              className="flex w-72 shrink-0 flex-col rounded-xl border border-zinc-200 bg-zinc-100/70"
            >
              <div className="flex items-center justify-between border-b border-zinc-200 bg-white px-3.5 py-3 rounded-t-xl">
                <div className="flex items-center gap-2">
                  <span className={`h-2 w-2 rounded-full ${stage.dot}`} />
                  <span className="text-xs font-semibold text-zinc-900">{stage.label}</span>
                </div>
                <span className="rounded-full bg-zinc-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-zinc-600 tabular-nums">
                  {cards.length}
                </span>
              </div>

              <div className="flex-1 space-y-2.5 p-2.5">
                {cards.length === 0 ? (
                  <div className="flex h-24 items-center justify-center rounded-lg border border-dashed border-zinc-300 text-[11px] text-zinc-400">
                    Drop leads here
                  </div>
                ) : (
                  cards.map((lead) => (
                    <div
                      key={lead.id}
                      draggable
                      onDragStart={() => setDraggingId(lead.id)}
                      onDragEnd={() => setDraggingId(null)}
                      className="cursor-grab rounded-lg border border-zinc-200 bg-white p-3.5 shadow-2xs transition hover:border-zinc-300 active:cursor-grabbing"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <Link
                          href={`/leads/${lead.id}`}
                          className="text-xs font-semibold text-zinc-950 hover:underline"
                        >
                          {lead.name}
                        </Link>
                        <Link
                          href={`/leads/${lead.id}`}
                          aria-label={`Open ${lead.name}`}
                          className="text-zinc-400 hover:text-zinc-800"
                        >
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </Link>
                      </div>

                      {lead.company && (
                        <div className="mt-0.5 truncate text-[11px] text-zinc-500">
                          {lead.company}
                        </div>
                      )}

                      <div className="mt-2.5 flex items-center justify-between gap-2">
                        <PriorityBadge priority={lead.latest_qualification_status} />
                        <span className="font-mono text-[11px] font-medium text-zinc-700 tabular-nums">
                          {formatCurrency(lead.budget)}
                        </span>
                      </div>

                      <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-zinc-100 pt-2 text-[11px] text-zinc-500">
                        <span className="inline-flex items-center gap-1 truncate">
                          <UserCheck className="h-3 w-3 text-zinc-400" />
                          {lead.assigned_to_user_id
                            ? memberNameById.get(lead.assigned_to_user_id) || "Assigned"
                            : "Unassigned"}
                        </span>

                        <select
                          aria-label={`Move ${lead.name} stage`}
                          disabled={movingId === lead.id}
                          value={normalizeStage(lead.status)}
                          onChange={(e) =>
                            void moveLeadToStage(lead.id, e.target.value as LeadStatus)
                          }
                          className="rounded border border-zinc-200 bg-zinc-50 px-1.5 py-0.5 text-[10px] font-medium text-zinc-700"
                        >
                          {PIPELINE_STAGES.map((opt) => (
                            <option key={opt.key} value={opt.key}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

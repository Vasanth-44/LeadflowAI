"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CalendarClock,
  Check,
  CheckCircle2,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { ApiError, listFollowUps, updateFollowUp } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { LeadFollowUp } from "@/lib/types";

export default function FollowUpsPage() {
  const [items, setItems] = useState<LeadFollowUp[]>([]);
  const [filter, setFilter] = useState<"ALL" | "PENDING" | "OVERDUE" | "COMPLETED">("PENDING");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadFollowUps = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listFollowUps({
        reminder_status:
          filter === "PENDING"
            ? "PENDING"
            : filter === "COMPLETED"
              ? "COMPLETED"
              : undefined,
        overdue_only: filter === "OVERDUE",
      });
      setItems(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load follow-ups.");
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await listFollowUps({
          reminder_status:
            filter === "PENDING"
              ? "PENDING"
              : filter === "COMPLETED"
                ? "COMPLETED"
                : undefined,
          overdue_only: filter === "OVERDUE",
        });
        if (cancelled) return;
        setItems(data);
        setError(null);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Failed to load follow-ups.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [filter]);

  async function handleStatusChange(
    followUpId: number,
    status: "COMPLETED" | "CANCELLED" | "PENDING"
  ) {
    setBusyId(followUpId);
    setError(null);
    try {
      await updateFollowUp(followUpId, { reminder_status: status });
      await loadFollowUps();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update follow-up.");
    } finally {
      setBusyId(null);
    }
  }

  const overdueCount = items.filter((i) => i.is_overdue).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">Follow-up Tasks</h1>
          <p className="mt-1 text-sm text-zinc-500">
            Track scheduled outreach, overdue reminders, and completed prospect check-ins.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadFollowUps()}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {overdueCount > 0 && filter !== "COMPLETED" && (
        <div className="flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
          <span>
            You have <span className="font-semibold">{overdueCount}</span> overdue follow-up task
            {overdueCount === 1 ? "" : "s"} awaiting action.
          </span>
        </div>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2">
        {(
          [
            { id: "PENDING", label: "Pending" },
            { id: "OVERDUE", label: "Overdue Only" },
            { id: "COMPLETED", label: "Completed" },
            { id: "ALL", label: "All Tasks" },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setFilter(tab.id)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              filter === tab.id
                ? "bg-zinc-900 text-white"
                : "border border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xs">
        {loading && items.length === 0 ? (
          <div className="space-y-2 p-5">
            <div className="h-12 animate-pulse rounded-lg bg-zinc-100" />
            <div className="h-12 animate-pulse rounded-lg bg-zinc-100" />
          </div>
        ) : items.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <CalendarClock className="mx-auto h-7 w-7 text-zinc-300" />
            <p className="mt-2 text-sm font-medium text-zinc-800">No follow-ups in this view</p>
            <p className="mt-1 text-xs text-zinc-500">
              Schedule a follow-up from any lead&apos;s detail page.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-zinc-100">
            {items.map((fu) => (
              <div
                key={fu.id}
                className="flex flex-col justify-between gap-4 px-5 py-4 sm:flex-row sm:items-center"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-zinc-950">{fu.title}</span>
                    {fu.is_overdue && (
                      <span className="rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[10px] font-semibold text-red-700">
                        OVERDUE
                      </span>
                    )}
                    {fu.reminder_status === "COMPLETED" && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                        <CheckCircle2 className="h-3 w-3" /> Completed
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-zinc-500">
                    <Link
                      href={`/leads/${fu.lead_id}`}
                      className="font-medium text-zinc-800 hover:underline"
                    >
                      Lead: {fu.lead_name || `#${fu.lead_id}`}
                    </Link>
                    <span>Due: {formatDateTime(fu.due_at)}</span>
                    {fu.assigned_user_name && <span>Owner: {fu.assigned_user_name}</span>}
                  </div>
                  {fu.notes && <p className="mt-1.5 text-xs text-zinc-600">{fu.notes}</p>}
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {fu.reminder_status === "PENDING" ? (
                    <>
                      <button
                        type="button"
                        disabled={busyId === fu.id}
                        onClick={() => void handleStatusChange(fu.id, "COMPLETED")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Complete
                      </button>
                      <button
                        type="button"
                        disabled={busyId === fu.id}
                        onClick={() => void handleStatusChange(fu.id, "CANCELLED")}
                        className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-600 hover:bg-zinc-50 disabled:opacity-50"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={busyId === fu.id}
                      onClick={() => void handleStatusChange(fu.id, "PENDING")}
                      className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
                    >
                      Reopen
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

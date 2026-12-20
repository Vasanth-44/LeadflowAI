import React from "react";

const PRIORITY_STYLES: Record<string, string> = {
  HOT: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  WARM: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  COLD: "bg-sky-500/15 text-sky-300 border-sky-500/40",
};

const STATUS_STYLES: Record<string, string> = {
  NEW: "bg-indigo-500/15 text-indigo-300 border-indigo-500/40",
  CONTACTED: "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
  QUALIFIED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  CONVERTED: "bg-green-500/20 text-green-300 border-green-500/50",
  DISQUALIFIED: "bg-slate-500/20 text-slate-300 border-slate-500/40",
};

export function PriorityBadge({ priority }: { priority: string }) {
  const style =
    PRIORITY_STYLES[priority.toUpperCase()] ??
    "bg-slate-500/15 text-slate-300 border-slate-500/40";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide ${style}`}
    >
      {priority}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const style =
    STATUS_STYLES[status.toUpperCase()] ??
    "bg-slate-500/15 text-slate-300 border-slate-500/40";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${style}`}
    >
      {status}
    </span>
  );
}

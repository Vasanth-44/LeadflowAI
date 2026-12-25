import React from "react";

const PRIORITY_STYLES: Record<string, { pill: string; dot: string; label: string }> = {
  HOT: {
    pill: "bg-red-50 text-red-700 border-red-200",
    dot: "bg-red-600",
    label: "HOT",
  },
  WARM: {
    pill: "bg-amber-50 text-amber-800 border-amber-200",
    dot: "bg-amber-500",
    label: "WARM",
  },
  COLD: {
    pill: "bg-zinc-100 text-zinc-700 border-zinc-300",
    dot: "bg-zinc-500",
    label: "COLD",
  },
};

const STATUS_STYLES: Record<string, string> = {
  NEW: "bg-zinc-100 text-zinc-800 border-zinc-300",
  CONTACTED: "bg-sky-50 text-sky-800 border-sky-200",
  MEETING_SCHEDULED: "bg-amber-50 text-amber-800 border-amber-200",
  PROPOSAL_SENT: "bg-orange-50 text-orange-800 border-orange-200",
  NEGOTIATION: "bg-teal-50 text-teal-800 border-teal-200",
  WON: "bg-emerald-50 text-emerald-700 border-emerald-200",
  CONVERTED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  QUALIFIED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  LOST: "bg-red-50 text-red-700 border-red-200",
  DISQUALIFIED: "bg-zinc-100 text-zinc-500 border-zinc-200",
};

export function PriorityBadge({ priority }: { priority: string | null | undefined }) {
  if (!priority) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-0.5 text-[11px] font-medium text-zinc-500">
        <span className="h-1.5 w-1.5 rounded-full bg-zinc-400" />
        Unqualified
      </span>
    );
  }
  const key = priority.toUpperCase();
  const cfg = PRIORITY_STYLES[key] ?? {
    pill: "bg-zinc-100 text-zinc-700 border-zinc-200",
    dot: "bg-zinc-500",
    label: key,
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${cfg.pill}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} />
      {cfg.label}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const key = status.toUpperCase();
  const style =
    STATUS_STYLES[key] ?? "bg-zinc-100 text-zinc-700 border-zinc-200";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide ${style}`}
    >
      {key.replaceAll("_", " ")}
    </span>
  );
}

export function SourceBadge({ source }: { source: string }) {
  return (
    <span className="inline-flex items-center rounded-md border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-xs font-medium capitalize text-zinc-700">
      {source.replaceAll("_", " ")}
    </span>
  );
}

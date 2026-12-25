import React from "react";

export interface DistributionBarItem {
  label: string;
  count: number;
  barClass: string;
  sublabel?: string;
}

export function HorizontalBarList({
  items,
  emptyText = "No data recorded yet.",
}: {
  items: DistributionBarItem[];
  emptyText?: string;
}) {
  const total = items.reduce((sum, item) => sum + item.count, 0);

  if (items.length === 0 || total === 0) {
    return (
      <div className="flex h-28 items-center justify-center rounded-lg border border-dashed border-zinc-200 bg-zinc-50/50 text-xs text-zinc-500">
        {emptyText}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {items.map((item) => {
        const pct = total > 0 ? Math.round((item.count / total) * 100) : 0;
        return (
          <div key={item.label} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <span className="font-medium text-zinc-800">{item.label}</span>
                {item.sublabel && (
                  <span className="text-[11px] text-zinc-500">{item.sublabel}</span>
                )}
              </div>
              <div className="font-mono tabular-nums text-zinc-800">
                {item.count}{" "}
                <span className="text-zinc-400">({pct}%)</span>
              </div>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-100">
              <div
                className={`h-full rounded-full transition-all duration-300 ${item.barClass}`}
                style={{ width: `${Math.max(pct, item.count > 0 ? 4 : 0)}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function SegmentedBar({
  segments,
}: {
  segments: { label: string; count: number; colorClass: string; textClass: string }[];
}) {
  const total = segments.reduce((sum, s) => sum + s.count, 0);

  if (total === 0) {
    return (
      <div className="space-y-2">
        <div className="h-2.5 w-full rounded-full bg-zinc-100" />
        <p className="text-xs text-zinc-500">No qualified leads scored yet.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-zinc-100">
        {segments.map((seg) => {
          const pct = (seg.count / total) * 100;
          if (pct <= 0) return null;
          return (
            <div
              key={seg.label}
              title={`${seg.label}: ${seg.count}`}
              className={`h-full ${seg.colorClass}`}
              style={{ width: `${pct}%` }}
            />
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
        {segments.map((seg) => {
          const pct = Math.round((seg.count / total) * 100);
          return (
            <div key={seg.label} className="flex items-center gap-2 text-xs">
              <span className={`h-2 w-2 rounded-full ${seg.colorClass}`} />
              <span className="text-zinc-600">{seg.label}</span>
              <span className={`font-mono font-semibold tabular-nums ${seg.textClass}`}>
                {seg.count}
              </span>
              <span className="text-[11px] text-zinc-400">({pct}%)</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

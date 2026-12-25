export function formatCurrency(
  value: string | number | null | undefined,
  options?: { empty?: string; decimals?: number }
): string {
  const fallback = options?.empty ?? "—";
  if (value === null || value === undefined || value === "") return fallback;
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: options?.decimals ?? 0,
  }).format(num);
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function formatShortDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function formatAnalysisBudget(
  min?: number | null,
  max?: number | null,
  currency?: string | null
): string {
  const curr = currency || "INR";
  if (min != null && max != null) {
    return `${curr} ${min.toLocaleString("en-IN")} – ${max.toLocaleString("en-IN")}`;
  }
  if (min != null) return `${curr} ${min.toLocaleString("en-IN")}+`;
  if (max != null) return `Up to ${curr} ${max.toLocaleString("en-IN")}`;
  return "Not mentioned";
}

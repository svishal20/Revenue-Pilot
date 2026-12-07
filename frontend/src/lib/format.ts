/**
 * Formatting helpers. Backend monetary/decimal fields are always JSON
 * strings (see types/api.ts) -- these helpers are the single place
 * that parses them for display, so no component does its own ad-hoc
 * `Number(x)` that could silently produce NaN.
 */

export function toNumber(value: string | number | null | undefined): number {
  if (value === null || value === undefined) return 0;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : 0;
}

export function formatCurrency(value: string | number | null | undefined): string {
  const n = toNumber(value);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(n);
}

export function formatNumber(value: string | number | null | undefined): string {
  return new Intl.NumberFormat("en-IN").format(toNumber(value));
}

export function formatPercent(value: string | number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return "—";
  return `${toNumber(value).toFixed(digits)}%`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-IN", { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-IN", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatRelativeTime(value: string | null | undefined): string {
  if (!value) return "—";
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) return "—";
  const diffMs = Date.now() - then;
  const diffMinutes = Math.round(diffMs / 60000);
  if (Math.abs(diffMinutes) < 1) return "just now";
  if (Math.abs(diffMinutes) < 60) return `${diffMinutes}m ago`;
  const diffHours = Math.round(diffMinutes / 60);
  if (Math.abs(diffHours) < 24) return `${diffHours}h ago`;
  const diffDays = Math.round(diffHours / 24);
  return `${diffDays}d ago`;
}

/**
 * The backend's ActionExecutionStatus state machine has no separate
 * "recovered" state -- a successfully executed payment_recovery
 * action IS the recovery. This purely presentational helper surfaces
 * that distinction (Phase 14 Actions page requirement) without
 * inventing a second, duplicate state system in the backend.
 */
export function actionDisplayStatus(actionType: string, status: string): string {
  if (actionType === "payment_recovery" && status === "executed") return "recovered";
  return status;
}

export function titleCase(value: string | null | undefined): string {
  if (!value) return "—";
  return value
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

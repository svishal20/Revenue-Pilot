import type { HTMLAttributes } from "react";

type Tone = "neutral" | "success" | "warning" | "danger" | "info" | "brand";

const toneClasses: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-700",
  success: "bg-emerald-50 text-emerald-700",
  warning: "bg-amber-50 text-amber-700",
  danger: "bg-red-50 text-red-700",
  info: "bg-sky-50 text-sky-700",
  brand: "bg-brand/10 text-brand",
};

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: Tone;
}

export function Badge({ tone = "neutral", className = "", ...props }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${toneClasses[tone]} ${className}`}
      {...props}
    />
  );
}

const STATUS_TONE: Record<string, Tone> = {
  // Generic
  allow: "success",
  allowed: "success",
  active: "success",
  paid: "success",
  captured: "success",
  authorized: "success",
  completed: "success",
  executed: "success",
  recovered: "success",
  converted: "success",
  vip: "brand",
  new: "info",
  sent: "info",
  approved: "info",
  created: "info",
  previewed: "neutral",
  proposed: "neutral",
  pending: "neutral",
  draft: "neutral",
  requires_review: "warning",
  deny: "danger",
  denied: "danger",
  failed: "danger",
  cancelled: "danger",
  rejected: "danger",
  blocked: "danger",
  cart_abandoned: "warning",
  expired: "danger",
  at_risk: "warning",
  churned: "danger",
  refunded: "warning",
};

export function statusTone(status: string | null | undefined): Tone {
  if (!status) return "neutral";
  return STATUS_TONE[status.toLowerCase()] ?? "neutral";
}

export function StatusBadge({ status }: { status: string | null | undefined }) {
  if (!status) return <Badge>—</Badge>;
  return <Badge tone={statusTone(status)}>{status.replace(/_/g, " ")}</Badge>;
}

/**
 * Phase 13/14 requirement: every real Razorpay integration point must
 * be UNAMBIGUOUSLY labelled as Test Mode -- no screen showing a
 * payment link, provider reference, or recovery action may look like
 * it processed a real/live payment.
 */
export function RazorpayTestModeBadge({ className = "" }: { className?: string }) {
  return (
    <Badge tone="info" className={`normal-case ${className}`}>
      Razorpay Test Mode
    </Badge>
  );
}

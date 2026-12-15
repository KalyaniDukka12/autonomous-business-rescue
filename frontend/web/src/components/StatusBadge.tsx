import { Badge, type BadgeProps } from "@/components/ui/badge";
import { humanize } from "@/lib/format";

type Variant = NonNullable<BadgeProps["variant"]>;

const STATUS: Record<string, Variant> = {
  DETECTED: "info", MONITORED: "info", INVESTIGATED: "violet", IN_PROGRESS: "info", EDITED: "info",
  AWAITING_APPROVAL: "warning", PENDING: "warning",
  EXECUTED: "success", COMPLETE: "success", COMPLETED: "success", APPROVED: "success", RESERVED: "success",
  SIMULATED: "success", REVIEWED: "success", RESOLVED: "success",
  ESCALATED: "danger", REJECTED: "danger", FAILED: "danger", EXECUTION_FAILED: "danger",
  SUPERSEDED: "neutral", NOT_STARTED: "neutral", DRAFT: "neutral", UNKNOWN: "neutral",
};

const SEVERITY: Record<string, Variant> = { CRITICAL: "danger", HIGH: "warning", MEDIUM: "info", LOW: "neutral", NONE: "neutral" };

const DOT: Record<Variant, string> = {
  default: "bg-primary", neutral: "bg-slate-400", success: "bg-emerald-500", warning: "bg-amber-500",
  danger: "bg-red-500", info: "bg-blue-500", violet: "bg-violet-500", outline: "bg-slate-400",
};

export function statusVariant(status: string | null | undefined): Variant {
  return STATUS[(status ?? "").toUpperCase()] ?? "neutral";
}

export function StatusBadge({ status, className }: { status: string | null | undefined; className?: string }) {
  const variant = statusVariant(status);
  return (
    <Badge variant={variant} className={className}>
      <span className={`h-1.5 w-1.5 rounded-full ${DOT[variant]}`} />
      {humanize(status)}
    </Badge>
  );
}

export function SeverityBadge({ severity, className }: { severity: string | null | undefined; className?: string }) {
  const variant = SEVERITY[(severity ?? "").toUpperCase()] ?? "neutral";
  return <Badge variant={variant} className={className}>{humanize(severity)}</Badge>;
}

export function SourceBadge({ source }: { source: string | null | undefined }) {
  const llm = (source ?? "").toLowerCase().includes("llm") || (source ?? "").toLowerCase().includes("ollama");
  return <Badge variant={llm ? "violet" : "neutral"} title="Who wrote this text: the local LLM or deterministic templates">{llm ? "LLM-worded" : "Deterministic"} · {source ?? "—"}</Badge>;
}

export function SimulatedBadge() {
  return <Badge variant="info" className="uppercase tracking-wide">Simulated</Badge>;
}

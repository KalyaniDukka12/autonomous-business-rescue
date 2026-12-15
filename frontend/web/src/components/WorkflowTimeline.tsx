import {
  Activity, AlertOctagon, BrainCircuit, Check, CircleDashed, Clock, Mail, PauseCircle, Radar, RotateCcw, Scale, Search, SkipForward, UserCheck, X,
  type LucideIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { elapsed, formatTime, humanize, money, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { IncidentRow, TimelineEntry, WorkflowStatus } from "@/types/api";

type StageState = "complete" | "paused" | "pending" | "blocked" | "skipped" | "failed" | "escalated" | "rejected";

interface StageDef { key: string; label: string; agents: string[]; icon: LucideIcon }

const STAGES: StageDef[] = [
  { key: "monitoring", label: "Monitoring", agents: ["monitoring", "cross_incident"], icon: Radar },
  { key: "investigation", label: "Investigation", agents: ["investigation"], icon: Search },
  { key: "decision", label: "Decision", agents: ["decision"], icon: Scale },
  { key: "approval", label: "Human Approval", agents: ["human_approval_gate"], icon: UserCheck },
  { key: "execution", label: "Execution", agents: ["execution"], icon: Activity },
  { key: "communication", label: "Communication", agents: ["communication"], icon: Mail },
  { key: "learning", label: "Learning", agents: ["learning"], icon: BrainCircuit },
];

const STATE_STYLE: Record<StageState, { ring: string; label: string; badge: "success" | "warning" | "danger" | "neutral" | "info"; icon: LucideIcon }> = {
  complete: { ring: "bg-emerald-500 text-white border-emerald-500", label: "Completed", badge: "success", icon: Check },
  paused: { ring: "bg-amber-50 text-amber-600 border-amber-400 animate-pulse-ring", label: "Awaiting human", badge: "warning", icon: PauseCircle },
  pending: { ring: "bg-card text-slate-400 border-slate-200 border-dashed", label: "Not started", badge: "neutral", icon: CircleDashed },
  blocked: { ring: "bg-slate-50 text-slate-400 border-slate-300 border-dashed", label: "Waiting", badge: "neutral", icon: Clock },
  skipped: { ring: "bg-slate-100 text-slate-400 border-slate-200", label: "Skipped", badge: "neutral", icon: SkipForward },
  failed: { ring: "bg-red-500 text-white border-red-500", label: "Failed", badge: "danger", icon: X },
  escalated: { ring: "bg-red-50 text-red-600 border-red-400", label: "Escalated", badge: "danger", icon: AlertOctagon },
  rejected: { ring: "bg-red-50 text-red-600 border-red-300", label: "Rejected", badge: "danger", icon: X },
};

interface StageView { def: StageDef; state: StageState; last?: TimelineEntry; attempts: number; since: string | null; summary?: string }

function computeStages(wf: WorkflowStatus, incident?: IncidentRow | null): StageView[] {
  const timeline = wf.timeline ?? [];
  const escalation = timeline.find((e) => e.agent === "escalation");
  const decisionEscalated = timeline.some((e) => e.agent === "decision" && e.status === "escalated");

  return STAGES.map((def) => {
    const entries = timeline.filter((e) => def.agents.includes(e.agent));
    const last = entries.at(-1);
    const idx = last ? timeline.lastIndexOf(last) : -1;
    const since = idx > 0 ? elapsed(timeline[idx - 1].at, last!.at) : null;
    let state: StageState = "pending";

    if (wf.exists) {
      switch (def.key) {
        case "decision":
          state = last ? (last.status === "escalated" ? "escalated" : "complete") : "pending";
          break;
        case "approval":
          if (wf.paused_for_approval) state = "paused";
          else if (last) state = last.status === "approved" ? "complete" : last.status === "rejected" ? "rejected" : "complete";
          else if (decisionEscalated) state = "skipped";
          break;
        case "execution":
          if (last) state = last.status === "failed" ? "failed" : "complete";
          else if (wf.paused_for_approval) state = "blocked";
          else if (escalation) state = "skipped";
          break;
        default:
          if (last) state = last.status === "failed" ? "failed" : "complete";
          else if (wf.paused_for_approval) state = "blocked";
      }
    }
    return { def, state, last, attempts: def.key === "monitoring" ? Math.min(entries.length, 1) : entries.length, since, summary: summarise(def.key, state, wf, incident) };
  });
}

function summarise(key: string, state: StageState, wf: WorkflowStatus, incident?: IncidentRow | null): string | undefined {
  if (state === "pending") return undefined;
  if (state === "blocked") return undefined;
  const inv = incident?.investigation;
  const dec = incident?.decision;
  switch (key) {
    case "monitoring": {
      const ev = incident?.detection_evidence;
      if (!incident) return undefined;
      const parts = [`Priority ${incident.priority_score}`];
      if (ev?.threshold_rule?.breached) parts.push(`${ev.threshold_rule.rule} breached`);
      if (ev?.supplier_anomaly?.is_anomaly) parts.push(`${ev.supplier_anomaly.severity.toLowerCase()} supplier anomaly`);
      if (wf.group_id) parts.push(`grouped in ${wf.group_id}`);
      return parts.join(" · ");
    }
    case "investigation":
      return inv ? `Shortage ${inv.shortage_quantity} units · confidence ${pct(inv.confidence)}` : undefined;
    case "decision":
      if (!dec) return undefined;
      if (dec.escalation_required) return dec.escalation_reason ?? "No feasible option";
      return `${dec.options.length} option(s) · recommended ${dec.recommended_option ?? "—"}`;
    case "approval": {
      if (state === "paused") return `Waiting on ${wf.pending_approval_id}. The checkpoint is saved; execution has not started.`;
      if (state === "skipped") return "No approval needed: escalated at decision.";
      const h = wf.approval_history.filter((a) => a.status !== "PENDING").at(-1);
      return h ? `${humanize(h.status)}: ${h.option}${wf.rejection_count ? ` · ${wf.rejection_count} rejection(s)` : ""}` : undefined;
    }
    case "execution": {
      if (state === "skipped") return "Skipped: incident escalated.";
      const ex = incident?.execution;
      if (!ex) return undefined;
      return [humanize(ex.status), ex.purchase_order_id, ex.actual_cost !== undefined ? money(ex.actual_cost) : null].filter(Boolean).join(" · ");
    }
    case "communication": {
      const c = incident?.communications;
      return c ? `${c.length} stakeholder draft(s), none sent` : undefined;
    }
    case "learning": {
      const l = incident?.learning;
      return l ? `${l.similar_incidents.length} similar case(s) · ${l.recommendations.length} recommendation(s)` : undefined;
    }
  }
  return undefined;
}

export function WorkflowTimeline({ workflow, incident, showEvents = false, className }: {
  workflow: WorkflowStatus; incident?: IncidentRow | null; showEvents?: boolean; className?: string;
}) {
  const stages = computeStages(workflow, incident);
  const escalation = workflow.timeline.find((e) => e.agent === "escalation");
  const decisions = workflow.timeline.filter((e) => e.agent === "decision").length;

  return (
    <div className={cn("space-y-4", className)}>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span className="font-mono">{workflow.thread_id}</span>
        {workflow.plan_owner_incident_id !== workflow.incident_id && (
          <Badge variant="info">Plan owned by {workflow.plan_owner_incident_id}</Badge>
        )}
        {!workflow.exists && <Badge variant="neutral">Workflow not started</Badge>}
        {workflow.next_nodes.length > 0 && <Badge variant="warning">Next node: {workflow.next_nodes.join(", ")}</Badge>}
      </div>

      <div className="wf-wrap">
      <ol className="wf-steps">
        {stages.map((s, i) => {
          const style = STATE_STYLE[s.state];
          const Icon = s.state === "complete" || s.state === "pending" ? s.def.icon : style.icon;
          const next = stages[i + 1];
          return (
            <li key={s.def.key} className="wf-step relative flex min-w-0 gap-3">
              {next && (
                <span
                  aria-hidden
                  className={cn(
                    "wf-line absolute",
                    next.state === "pending" || next.state === "blocked" || next.state === "skipped" ? "bg-slate-200" : "bg-emerald-400",
                  )}
                />
              )}
              <div className={cn("relative z-10 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 transition-colors", style.ring)}>
                <Icon className="h-4 w-4" />
              </div>
              <div className="wf-body min-w-0 flex-1 pb-2">
                <p className="text-xs font-semibold text-foreground">{s.def.label}</p>
                <div className="wf-badges mt-1 flex flex-wrap items-center gap-1">
                  <Badge variant={style.badge} className="text-[10px]">{style.label}</Badge>
                  {s.attempts > 1 && <Badge variant="outline" className="text-[10px]" title="Times this stage ran (rejection loop)">×{s.attempts}</Badge>}
                </div>
                {s.last && (
                  <p className="mt-1 text-[10px] text-muted-foreground tabular" title="Completion time recorded by the workflow (no start time is recorded)">
                    Done {formatTime(s.last.at)}{s.since ? ` · +${s.since}` : ""}
                  </p>
                )}
                {s.summary && <p className="wf-summary mt-1 text-[11px] leading-snug text-slate-600 [overflow-wrap:anywhere]" title={s.summary}>{s.summary}</p>}
              </div>
            </li>
          );
        })}
      </ol>
      </div>

      {workflow.paused_for_approval && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
          <PauseCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <span>
            <strong>The workflow is paused at the human approval gate.</strong> The LangGraph state is checkpointed. Execution, communication and learning will run only after an approver decides on <span className="font-mono">{workflow.pending_approval_id}</span>.
          </span>
        </div>
      )}
      {decisions > 1 && (
        <div className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
          <RotateCcw className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
          <span>Rejection loop: the Decision agent re-scored the options {decisions - 1} time(s) after a rejection, excluding the rejected option(s).</span>
        </div>
      )}
      {escalation && (
        <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50/70 px-3 py-2 text-xs text-red-900">
          <AlertOctagon className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <span><strong>Escalated</strong> at {formatTime(escalation.at)}. Communication and learning still ran on the escalation path.</span>
        </div>
      )}

      {showEvents && workflow.timeline.length > 0 && (
        <div>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Recorded workflow events</p>
          <ol className="space-y-1.5 border-l-2 border-slate-200 pl-4">
            {workflow.timeline.map((e, i) => (
              <li key={i} className="relative flex flex-wrap items-baseline gap-x-2 text-xs">
                <span className={cn("absolute -left-[21px] top-1 h-2 w-2 rounded-full",
                  e.status === "complete" || e.status === "approved" ? "bg-emerald-500" : e.status === "failed" || e.status === "rejected" || e.status === "escalated" ? "bg-red-500" : "bg-slate-400")} />
                <span className="font-mono text-muted-foreground tabular">{formatTime(e.at)}</span>
                <span className="font-medium text-foreground">{humanize(e.agent)}</span>
                <span className="text-muted-foreground">{e.status}</span>
                {i > 0 && elapsed(workflow.timeline[i - 1].at, e.at) && (
                  <span className="text-[10px] text-slate-400">+{elapsed(workflow.timeline[i - 1].at, e.at)} since previous event</span>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

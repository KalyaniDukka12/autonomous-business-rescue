import { Award, CheckCircle2, XCircle } from "lucide-react";
import { CRITERIA_COLORS } from "@/components/chartTheme";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { humanize, money, num, pct } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { CriterionKey, DecisionOption } from "@/types/api";

export const CRITERIA: CriterionKey[] = ["cost_efficiency", "delivery_feasibility", "supplier_reliability", "customer_impact", "operational_risk"];

/** Renders one recovery option exactly as scored by the backend decision engine. */
export function OptionCard({ option, recommended, note, compact }: { option: DecisionOption; recommended?: boolean; note?: string; compact?: boolean }) {
  const cb = option.cost_breakdown;
  return (
    <div className={cn("relative flex flex-col rounded-xl border bg-card p-4 shadow-card", recommended && "border-primary/50 ring-2 ring-primary/15")}>
      {recommended && (
        <div className="absolute -top-2.5 left-4 flex items-center gap-1 rounded-full bg-primary px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-primary-foreground shadow-sm">
          <Award className="h-3 w-3" /> Recommended
        </div>
      )}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-mono text-[10px] text-muted-foreground">{option.option_id}</p>
          <p className="mt-0.5 text-sm font-semibold leading-snug">{option.title}</p>
        </div>
        <div className="text-right">
          <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Final score</p>
          <p className={cn("text-2xl font-semibold tabular", recommended ? "text-primary" : "text-foreground")}>{num(option.total_score, 1)}</p>
        </div>
      </div>
      {!compact && <p className="mt-2 text-xs leading-relaxed text-slate-600">{option.description}</p>}

      <div className="mt-3 flex flex-wrap gap-1.5">
        <Badge variant={option.feasible ? "success" : "danger"}>{option.feasible ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}{option.feasible ? "Feasible" : "Not feasible"}</Badge>
        <Badge variant="neutral">{humanize(option.strategy)}</Badge>
        {option.late_days > 0 ? <Badge variant="warning">{option.late_days} late day(s)</Badge> : <Badge variant="success">On time</Badge>}
      </div>

      <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2.5 text-xs sm:grid-cols-3">
        <Metric label="Total cost" value={money(option.cost)} strong />
        <Metric label="Delivery" value={`${num(option.delivery_days, 1)} d`} />
        <Metric label="On-time share" value={pct(option.on_time_fraction)} />
        <Metric label="Supplier reliability" value={pct(option.reliability)} />
        <Metric label="Risk points" value={num(option.risk_points)} />
        <Metric label="Rescue qty" value={`${num(option.rescue_quantity)}${option.transfer_quantity ? ` + ${option.transfer_quantity} xfer` : ""}`} />
      </div>

      <div className="mt-4 rounded-lg bg-slate-50 p-3">
        <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Cost breakdown</p>
        <div className="space-y-1 text-xs tabular">
          <Row label="Procurement" value={money(cb.procurement)} />
          <Row label="Transfer" value={money(cb.transfer)} />
          <Row label="Modelled SLA penalty" value={money(cb.sla_penalty)} />
          <div className="border-t pt-1"><Row label="Total" value={money(cb.total)} strong /></div>
        </div>
      </div>

      <div className="mt-4 space-y-2">
        <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Criterion scores (0–100) · weighted contribution</p>
        {CRITERIA.map((k) => (
          <div key={k} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-0.5">
            <span className="text-[11px] text-slate-600">{humanize(k)}</span>
            <span className="text-[11px] tabular"><span className="font-semibold">{num(option.scores[k], 1)}</span> <span className="text-muted-foreground">→ {num(option.weighted_contributions?.[k], 1)}</span></span>
            <Progress value={option.scores[k]} className="col-span-2 h-1" color={CRITERIA_COLORS[k]} />
          </div>
        ))}
      </div>

      {note && <p className="mt-4 border-t pt-3 text-[11px] italic leading-relaxed text-slate-500">{note}</p>}
    </div>
  );
}

function Metric({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div>
      <p className="text-[10px] text-muted-foreground">{label}</p>
      <p className={cn("tabular", strong ? "text-sm font-semibold" : "font-medium")}>{value}</p>
    </div>
  );
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return <div className={cn("flex justify-between", strong && "font-semibold")}><span className="text-slate-600">{label}</span><span>{value}</span></div>;
}

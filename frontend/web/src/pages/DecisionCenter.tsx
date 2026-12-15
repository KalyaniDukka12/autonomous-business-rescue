import { Link } from "react-router-dom";
import { AlertOctagon, Ban, Calculator, Info, Scale, Sparkles } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Alert } from "@/components/Alert";
import { axisProps, CRITERIA_COLORS, gridProps, tooltipStyle } from "@/components/chartTheme";
import { IncidentPicker, useIncidentRoute } from "@/components/IncidentPicker";
import { BulletList } from "@/components/KeyValue";
import { CRITERIA, OptionCard } from "@/components/OptionCard";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/States";
import { SourceBadge, StatusBadge } from "@/components/StatusBadge";
import { WorkflowActions } from "@/components/WorkflowActions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NAV_ITEMS } from "@/config/navigation";
import { useIncident } from "@/hooks/queries";
import { formatDateTime, humanize, money, num, pct } from "@/lib/format";

export default function DecisionCenterPage() {
  const { incidentId, incidents } = useIncidentRoute("/decision", (r) => !!r.decision);
  const incident = useIncident(incidentId);
  const inc = incident.data;
  const dec = inc?.decision;

  const header = <PageHeader title="Decision Center" description={NAV_ITEMS[3].description} actions={<IncidentPicker basePath="/decision" value={incidentId} />} />;
  if (incidents.isError) return <>{header}<ErrorState error={incidents.error} onRetry={() => incidents.refetch()} /></>;
  if (!incidents.isLoading && !incidents.data?.rows.length) return <>{header}<EmptyState title="No incidents yet" description="Trigger a demo scenario from the Overview page." /></>;
  if (incident.isLoading || !inc) return <>{header}{incident.isError ? <ErrorState error={incident.error} /> : <PageSkeleton />}</>;

  if (!dec) {
    return (
      <>{header}
        <EmptyState icon={Scale} title="No decision yet" description="The Decision agent generates and scores recovery options after investigation. Run the rescue workflow to produce them." action={<WorkflowActions incidentId={inc.id} workflow={inc.workflow} />} />
      </>
    );
  }

  const options = [...dec.options].sort((a, b) => b.total_score - a.total_score);
  const recommended = options.find((o) => o.option_id === dec.recommended_option);
  const scoreData = options.map((o) => ({ name: o.option_id, ...o.scores }));
  const contribData = options.map((o) => ({ name: o.option_id, ...o.weighted_contributions }));
  const proof = dec.expedite_vs_penalty;
  const approvalId = inc.workflow.pending_approval_id ?? dec.approval_id;

  return (
    <div className="space-y-4">
      {header}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <Link to={`/incidents/${inc.id}`} className="font-mono font-semibold text-primary hover:underline">{inc.id}</Link>
        <StatusBadge status={inc.status} />
        <span className="text-muted-foreground">Evaluated {formatDateTime(dec.evaluated_at)}</span>
        {dec.member_incident_ids.length > 1 && <Badge variant="info">Plan covers {dec.member_incident_ids.join(", ")}</Badge>}
      </div>

      {dec.escalation_required && (
        <Alert tone="danger" title="Escalation required: no recommendation">{dec.escalation_reason}</Alert>
      )}

      {recommended && (
        <Card className="overflow-hidden border-primary/30">
          <div className="grid gap-0 lg:grid-cols-[1.4fr_1fr]">
            <div className="bg-gradient-to-br from-blue-50 via-white to-white p-5">
              <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-primary"><Sparkles className="h-3.5 w-3.5" /> Recommended strategy</div>
              <h2 className="mt-2 text-lg font-semibold">{recommended.title}</h2>
              <p className="font-mono text-[11px] text-muted-foreground">{recommended.option_id}</p>
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Headline label="Final score" value={num(recommended.total_score, 1)} />
                <Headline label="Total cost" value={money(recommended.cost)} />
                <Headline label="Delivery" value={`${num(recommended.delivery_days, 1)} d`} />
                <Headline label="Late days" value={String(recommended.late_days)} />
              </div>
              {approvalId && inc.workflow.paused_for_approval && (
                <Button asChild size="sm" className="mt-4"><Link to={`/approvals/${approvalId}`}>Review in Approval Center</Link></Button>
              )}
            </div>
            <div className="border-t p-5 lg:border-l lg:border-t-0">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Why it won (deterministic comparison)</p>
              <BulletList items={dec.winning_reasons} marker="bg-primary" />
            </div>
          </div>
        </Card>
      )}

      {dec.cost_warning && <Alert tone="warning" title="Cost warning">{dec.cost_warning}</Alert>}

      {proof && (
        <Card>
          <CardHeader className="flex-row items-center gap-2 space-y-0"><Calculator className="h-4 w-4 text-primary" /><CardTitle>Expedite vs SLA penalty</CardTitle><CardDescription className="ml-2">Arithmetic proof computed by the backend</CardDescription></CardHeader>
          <CardContent>
            <div className="grid gap-3 sm:grid-cols-3">
              <ProofBox title={`Expedite · ${proof.expedite_option_id}`} value={money(proof.expedite_total_cost)} active={proof.cheaper_option_id === proof.expedite_option_id} />
              <ProofBox title={`Wait · ${proof.wait_option_id}`} value={money(proof.wait_total_cost)} sub={`${proof.late_days_if_waiting} late day(s) × ${money(proof.sla_penalty_per_day)}/day`} active={proof.cheaper_option_id === proof.wait_option_id} />
              <ProofBox title="Difference" value={money(proof.cost_difference)} sub={proof.breakeven_delay_days !== null ? `Break-even at ${num(proof.breakeven_delay_days, 1)} delay days` : undefined} />
            </div>
            <p className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-xs leading-relaxed text-slate-700">{proof.verdict}</p>
          </CardContent>
        </Card>
      )}

      {options.length > 0 && (
        <>
          <div>
            <h2 className="mb-3 mt-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Recovery options ({options.length})</h2>
            <div className="grid gap-5 pt-2 md:grid-cols-2 2xl:grid-cols-3">
              {options.map((o) => <OptionCard key={o.option_id} option={o} recommended={o.option_id === dec.recommended_option} />)}
            </div>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Criterion scores by option</CardTitle><CardDescription>Raw 0–100 scores per criterion</CardDescription></CardHeader>
              <CardContent>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={scoreData} margin={{ left: -16, right: 8 }}>
                    <CartesianGrid {...gridProps} />
                    <XAxis dataKey="name" {...axisProps} tickFormatter={(v: string) => (v.length > 18 ? v.slice(0, 16) + "…" : v)} />
                    <YAxis domain={[0, 100]} {...axisProps} />
                    <Tooltip {...tooltipStyle} formatter={(v: number, n: string) => [num(v, 1), humanize(n)]} />
                    <Legend wrapperStyle={{ fontSize: 11 }} formatter={(v: string) => humanize(v)} />
                    {CRITERIA.map((k) => <Bar isAnimationActive={false} key={k} dataKey={k} fill={CRITERIA_COLORS[k]} radius={[3, 3, 0, 0]} maxBarSize={14} />)}
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Weighted contributions to final score</CardTitle><CardDescription>Stacked contributions (score × weight) as returned by the backend</CardDescription></CardHeader>
              <CardContent>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={contribData} layout="vertical" margin={{ left: 8, right: 16 }}>
                    <CartesianGrid {...gridProps} horizontal={false} vertical />
                    <XAxis type="number" domain={[0, 100]} {...axisProps} />
                    <YAxis type="category" dataKey="name" width={150} {...axisProps} tickFormatter={(v: string) => (v.length > 22 ? v.slice(0, 20) + "…" : v)} />
                    <Tooltip {...tooltipStyle} formatter={(v: number, n: string) => [num(v, 1), humanize(n)]} />
                    <Legend wrapperStyle={{ fontSize: 11 }} formatter={(v: string) => humanize(v)} />
                    {CRITERIA.map((k, i) => <Bar isAnimationActive={false} key={k} dataKey={k} stackId="w" fill={CRITERIA_COLORS[k]} maxBarSize={22} radius={i === CRITERIA.length - 1 ? [0, 4, 4, 0] : undefined} />)}
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader><CardTitle>Side-by-side comparison</CardTitle></CardHeader>
            <CardContent className="px-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Option</TableHead><TableHead className="text-right">Total cost</TableHead><TableHead className="text-right">Delivery</TableHead><TableHead className="text-right">Late</TableHead>
                    <TableHead>Feasible</TableHead><TableHead className="text-right">Reliability</TableHead><TableHead className="text-right">Risk pts</TableHead>
                    {CRITERIA.map((k) => <TableHead key={k} className="text-right">{humanize(k)}</TableHead>)}
                    <TableHead className="text-right">Final</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {options.map((o) => (
                    <TableRow key={o.option_id} className={o.option_id === dec.recommended_option ? "bg-blue-50/50" : undefined}>
                      <TableCell className="font-mono text-[11px]">{o.option_id === dec.recommended_option && "★ "}{o.option_id}</TableCell>
                      <TableCell className="text-right tabular">{money(o.cost)}</TableCell>
                      <TableCell className="text-right tabular">{num(o.delivery_days, 1)} d</TableCell>
                      <TableCell className="text-right tabular">{o.late_days}</TableCell>
                      <TableCell>{o.feasible ? <Badge variant="success">Yes</Badge> : <Badge variant="danger">No</Badge>}</TableCell>
                      <TableCell className="text-right tabular">{pct(o.reliability)}</TableCell>
                      <TableCell className="text-right tabular">{num(o.risk_points)}</TableCell>
                      {CRITERIA.map((k) => <TableCell key={k} className="text-right tabular">{num(o.scores[k], 1)}</TableCell>)}
                      <TableCell className="text-right font-semibold tabular">{num(o.total_score, 1)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}

      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
            <div><CardTitle>Trade-off explanation</CardTitle><CardDescription className="mt-1">Narrative only. It never changes a score.</CardDescription></div>
            <SourceBadge source={dec.narrative_source} />
          </CardHeader>
          <CardContent className="space-y-3 text-sm leading-relaxed text-slate-700">
            {dec.tradeoff_narrative ? (
              <>
                <p>{dec.tradeoff_narrative.summary}</p>
                {Object.entries(dec.tradeoff_narrative.option_notes).map(([id, note]) => (
                  <p key={id} className="text-xs"><span className="font-mono font-semibold">{id}</span>: {note}</p>
                ))}
                <p className="rounded-md bg-slate-50 p-3 text-xs">{dec.tradeoff_narrative.recommendation_rationale}</p>
              </>
            ) : <p className="text-xs text-muted-foreground">No narrative returned.</p>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Scoring weights</CardTitle><CardDescription>Source: {dec.weights_source}. Edit them in Learning &amp; Insights.</CardDescription></CardHeader>
          <CardContent className="space-y-2">
            {CRITERIA.map((k) => (
              <div key={k} className="flex items-center gap-3 text-xs">
                <span className="h-2.5 w-2.5 rounded-sm" style={{ background: CRITERIA_COLORS[k] }} />
                <span className="flex-1">{humanize(k)}</span>
                <span className="font-semibold tabular">{pct(dec.weights[k])}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {(dec.excluded_options.length > 0 || dec.strategies_not_generated.length > 0) && (
        <div className="grid gap-4 lg:grid-cols-2">
          <ReasonList icon={Ban} title="Excluded options" description="Removed from consideration (for example after a rejection)" rows={dec.excluded_options.map((e) => ({ id: e.option_id, reason: e.reason }))} />
          <ReasonList icon={Info} title="Strategies not generated" description="Conditions for these strategies did not hold" rows={dec.strategies_not_generated.map((e) => ({ id: e.strategy, reason: e.reason }))} />
        </div>
      )}
      {dec.escalation_required && !options.length && (
        <EmptyState icon={AlertOctagon} title="No feasible recovery option" description="The incident was escalated without an approval step. Executive and customer drafts are in Communications." />
      )}
    </div>
  );
}

function Headline({ label, value }: { label: string; value: string }) {
  return <div><p className="text-[10px] uppercase tracking-wide text-muted-foreground">{label}</p><p className="text-lg font-semibold tabular">{value}</p></div>;
}

function ProofBox({ title, value, sub, active }: { title: string; value: string; sub?: string; active?: boolean }) {
  return (
    <div className={`rounded-lg border p-3 ${active ? "border-emerald-300 bg-emerald-50/60" : "bg-slate-50/50"}`}>
      <p className="truncate font-mono text-[10px] text-muted-foreground">{title}</p>
      <p className="mt-1 text-xl font-semibold tabular">{value}</p>
      {sub && <p className="text-[11px] text-muted-foreground">{sub}</p>}
      {active && <Badge variant="success" className="mt-1">Cheaper</Badge>}
    </div>
  );
}

function ReasonList({ icon: Icon, title, description, rows }: { icon: typeof Ban; title: string; description: string; rows: { id: string; reason: string }[] }) {
  return (
    <Card>
      <CardHeader className="flex-row items-center gap-2 space-y-0"><Icon className="h-4 w-4 text-slate-500" /><div><CardTitle>{title}</CardTitle><CardDescription className="mt-1">{description}</CardDescription></div></CardHeader>
      <CardContent className="space-y-2">
        {rows.length ? rows.map((r) => (
          <div key={r.id} className="rounded-md border px-3 py-2 text-xs"><p className="font-mono font-semibold">{r.id}</p><p className="mt-0.5 text-slate-600">{r.reason}</p></div>
        )) : <p className="text-xs text-muted-foreground">None.</p>}
      </CardContent>
    </Card>
  );
}

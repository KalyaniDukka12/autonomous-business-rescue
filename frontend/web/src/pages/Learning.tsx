import { useEffect, useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { BookOpen, BrainCircuit, History, Lightbulb, SlidersHorizontal, Truck } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Alert } from "@/components/Alert";
import { axisProps, CRITERIA_COLORS, gridProps, tooltipStyle } from "@/components/chartTheme";
import { DataTable } from "@/components/DataTable";
import { BulletList, KeyValue, KeyValueGrid } from "@/components/KeyValue";
import { CRITERIA } from "@/components/OptionCard";
import { PageHeader } from "@/components/PageHeader";
import { CardSkeleton, EmptyState, ErrorState, TableSkeleton } from "@/components/States";
import { SourceBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { NAV_ITEMS } from "@/config/navigation";
import { useSaveWeights } from "@/hooks/mutations";
import { useHistory, useIncident, useIncidents, useInsights, useWeights } from "@/hooks/queries";
import { formatDateTime, humanize, money, num, pct } from "@/lib/format";
import type { CriterionKey, CriterionMap } from "@/types/api";

export default function LearningPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "incident";
  return (
    <div>
      <PageHeader title="Learning & Insights" description={NAV_ITEMS[7].description} />
      <Tabs value={tab} onValueChange={(v) => setParams((p) => { p.set("tab", v); return p; }, { replace: true })}>
        <TabsList>
          <TabsTrigger value="incident"><BrainCircuit /> Incident learning</TabsTrigger>
          <TabsTrigger value="history"><History /> Historical record</TabsTrigger>
          <TabsTrigger value="suppliers"><Truck /> Supplier insights</TabsTrigger>
          <TabsTrigger value="weights"><SlidersHorizontal /> Decision weights</TabsTrigger>
        </TabsList>
        <TabsContent value="incident"><IncidentLearning /></TabsContent>
        <TabsContent value="history"><HistoryTab /></TabsContent>
        <TabsContent value="suppliers"><SupplierInsights /></TabsContent>
        <TabsContent value="weights"><WeightsTab /></TabsContent>
      </Tabs>
    </div>
  );
}

function IncidentLearning() {
  const [params, setParams] = useSearchParams();
  const incidents = useIncidents();
  const withLearning = incidents.data?.rows.filter((r) => r.learning) ?? [];
  const selected = params.get("incident") ?? withLearning[0]?.id;
  const incident = useIncident(selected);
  const l = incident.data?.learning;

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-muted-foreground">Output of the Learning agent for one incident. It runs after execution or escalation.</p>
        <PickerBySearch value={selected} onChange={(id) => setParams((p) => { p.set("incident", id); return p; })} />
      </div>
      {incidents.isLoading || incident.isLoading ? <CardSkeleton rows={6} /> : incidents.isError ? <ErrorState error={incidents.error} /> : !selected ? (
        <EmptyState icon={BrainCircuit} title="No learning outputs yet" description="Approve a plan (or let an incident escalate) to let the Learning agent record the outcome." />
      ) : !l ? (
        <EmptyState icon={BrainCircuit} title={`No learning output for ${selected}`} description="The Learning agent has not run for this incident yet." />
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
            <Card className="border-t-[3px] border-t-slate-500">
              <CardHeader><CardTitle className="flex items-center gap-2"><BookOpen className="h-4 w-4 text-slate-500" />Recorded outcome <Badge variant="neutral">Historical fact</Badge></CardTitle><CardDescription>Stored as <span className="font-mono">{l.history_id}</span></CardDescription></CardHeader>
              <CardContent>
                <KeyValueGrid className="sm:grid-cols-2">
                  <KeyValue label="Strategy" value={humanize(l.recorded.strategy)} />
                  <KeyValue label="Resolution time" value={l.recorded.resolution_hours !== null ? `${l.recorded.resolution_hours} h` : "—"} />
                  <KeyValue label="Estimated cost" value={money(l.recorded.estimated_cost)} />
                  <KeyValue label="Actual cost" value={money(l.recorded.actual_cost)} />
                  {Object.entries(l.patterns ?? {}).map(([k, v]) => <KeyValue key={k} label={humanize(k)} value={num(v as number | null, 1)} />)}
                </KeyValueGrid>
                <p className="mt-4 text-[11px] text-muted-foreground">Business rules modified: <strong>{l.rules_modified ? "yes" : "no"}</strong>. The Learning agent never changes rules or weights.</p>
              </CardContent>
            </Card>
            <Card className="border-t-[3px] border-t-blue-500">
              <CardHeader className="flex-row items-start justify-between gap-2 space-y-0">
                <div><CardTitle className="flex items-center gap-2"><Lightbulb className="h-4 w-4 text-blue-600" />Prevention recommendations <Badge variant="info">Recommendation</Badge></CardTitle><CardDescription className="mt-1">Suggestions for a human to consider, not facts</CardDescription></div>
                <SourceBadge source={l.recommendation_source} />
              </CardHeader>
              <CardContent><BulletList items={l.recommendations} empty="No recommendations." marker="bg-blue-500" /></CardContent>
            </Card>
          </div>
          <Card>
            <CardHeader><CardTitle>Similar past cases</CardTitle><CardDescription>Historical incidents ranked by TF-IDF text similarity (scored by the backend)</CardDescription></CardHeader>
            <CardContent className="px-0">
              <DataTable
                rows={l.similar_incidents}
                getRowId={(r) => r.history_id}
                initialSort={{ key: "sim", dir: "desc" }}
                empty={<div className="px-5"><EmptyState title="No sufficiently similar past incident" className="py-6" /></div>}
                columns={[
                  { key: "id", header: "History", sortValue: (r) => r.history_id, cell: (r) => <span className="font-mono text-xs">{r.history_id}</span> },
                  { key: "sim", header: "Similarity", sortValue: (r) => r.similarity, cell: (r) => <div className="w-24"><span className="text-xs font-semibold tabular">{num(r.similarity, 2)}</span><Progress value={r.similarity} max={1} className="mt-1" /></div> },
                  { key: "sup", header: "Supplier", sortValue: (r) => r.supplier_id, cell: (r) => <span className="font-mono text-xs">{r.supplier_id ?? "—"}</span> },
                  { key: "strategy", header: "Strategy used", sortValue: (r) => r.strategy, cell: (r) => <Badge variant="neutral">{humanize(r.strategy)}</Badge> },
                  { key: "est", header: "Estimated", sortValue: (r) => r.estimated_cost, cell: (r) => <span className="tabular text-xs">{money(r.estimated_cost)}</span> },
                  { key: "act", header: "Actual", sortValue: (r) => r.actual_cost, cell: (r) => <span className="tabular text-xs">{money(r.actual_cost)}</span> },
                  { key: "summary", header: "Summary / resolution", cell: (r) => <div className="max-w-md text-xs"><p className="text-slate-700">{r.summary}</p><p className="mt-0.5 text-muted-foreground">{r.resolution}</p></div> },
                ]}
              />
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

function PickerBySearch({ value, onChange }: { value?: string; onChange: (id: string) => void }) {
  const incidents = useIncidents();
  return (
    <Select
      className="w-full sm:w-80"
      value={value ?? ""}
      onChange={(e) => onChange(e.target.value)}
      aria-label="Select incident"
    >
      {!value && <option value="">Select an incident</option>}
      {(incidents.data?.rows ?? []).map((r) => <option key={r.id} value={r.id}>{r.id} · {r.customer_name ?? r.title} · {r.learning ? "learning recorded" : "no learning yet"}</option>)}
    </Select>
  );
}

function HistoryTab() {
  const history = useHistory();
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2">Historical incidents <Badge variant="neutral">Historical facts</Badge></CardTitle><CardDescription>Resolved incidents stored in the knowledge base (seeded history + outcomes recorded by the Learning agent)</CardDescription></CardHeader>
      <CardContent className="px-0">
        {history.isLoading ? <TableSkeleton /> : history.isError ? <div className="px-5"><ErrorState error={history.error} onRetry={() => history.refetch()} /></div> : (
          <DataTable
            rows={history.data?.rows ?? []}
            getRowId={(r) => r.id}
            pageSize={10}
            initialSort={{ key: "resolved", dir: "desc" }}
            empty={<div className="px-5"><EmptyState title="No historical incidents" /></div>}
            columns={[
              { key: "id", header: "ID", sortValue: (r) => r.id, cell: (r) => <div><p className="font-mono text-xs">{r.id}</p>{r.incident_id && <Link to={`/incidents/${r.incident_id}`} className="font-mono text-[11px] text-primary hover:underline">{r.incident_id}</Link>}</div> },
              { key: "sup", header: "Supplier", sortValue: (r) => r.supplier_id, cell: (r) => <span className="font-mono text-xs">{r.supplier_id ?? "—"}</span> },
              { key: "strategy", header: "Strategy", sortValue: (r) => r.selected_strategy, cell: (r) => <Badge variant="neutral">{humanize(r.selected_strategy)}</Badge> },
              { key: "est", header: "Estimated", sortValue: (r) => r.estimated_cost, cell: (r) => <span className="tabular text-xs">{money(r.estimated_cost)}</span> },
              { key: "act", header: "Actual", sortValue: (r) => r.actual_cost, cell: (r) => <span className="tabular text-xs">{money(r.actual_cost)}</span> },
              { key: "hrs", header: "Hours", sortValue: (r) => r.resolution_hours, cell: (r) => <span className="tabular text-xs">{num(r.resolution_hours, 1)}</span> },
              { key: "outcome", header: "Supplier outcome", cell: (r) => r.supplier_outcome ? <span className="text-xs">{(r.supplier_outcome as { on_time?: boolean }).on_time ? <Badge variant="success">On time</Badge> : <Badge variant="warning">Late</Badge>} <span className="text-muted-foreground">delay {String((r.supplier_outcome as { delay_days?: number }).delay_days ?? "—")} d</span></span> : "—" },
              { key: "summary", header: "Summary", cell: (r) => <p className="line-clamp-2 max-w-sm text-xs text-slate-600" title={r.summary}>{r.summary}</p> },
              { key: "resolved", header: "Resolved", sortValue: (r) => r.resolved_at, cell: (r) => <span className="whitespace-nowrap text-xs text-muted-foreground">{formatDateTime(r.resolved_at)}</span> },
            ]}
          />
        )}
      </CardContent>
    </Card>
  );
}

function SupplierInsights() {
  const insights = useInsights();
  if (insights.isLoading) return <CardSkeleton rows={8} />;
  if (insights.isError || !insights.data) return <ErrorState error={insights.error} onRetry={() => insights.refetch()} />;
  const d = insights.data;
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Supplier performance history</CardTitle><CardDescription>Aggregated by the backend from historical incidents</CardDescription></CardHeader>
          <CardContent className="px-0">
            <DataTable
              rows={d.supplier_patterns}
              getRowId={(r) => r.supplier_id}
              columns={[
                { key: "sup", header: "Supplier", sortValue: (r) => r.name, cell: (r) => <div><p className="text-[13px] font-medium">{r.name}</p><p className="font-mono text-[11px] text-muted-foreground">{r.supplier_id}</p></div> },
                { key: "rel", header: "Reliability", sortValue: (r) => r.reliability, cell: (r) => <span className="tabular text-xs font-semibold">{pct(r.reliability)}</span> },
                { key: "cnt", header: "Incidents", sortValue: (r) => r.incident_count, cell: (r) => <span className="tabular text-xs">{r.incident_count}</span> },
                { key: "delay", header: "Avg delay", sortValue: (r) => r.average_delay_days, cell: (r) => <span className="tabular text-xs">{r.average_delay_days !== null ? `${r.average_delay_days} d` : "—"}</span> },
                { key: "var", header: "Avg cost variance", sortValue: (r) => r.average_cost_variance, cell: (r) => <span className="tabular text-xs">{money(r.average_cost_variance)}</span> },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Incidents per supplier</CardTitle><CardDescription>Count from the knowledge base</CardDescription></CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={d.supplier_patterns} margin={{ left: -16, right: 8 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="supplier_id" {...axisProps} />
                <YAxis allowDecimals={false} {...axisProps} />
                <Tooltip {...tooltipStyle} labelFormatter={(id) => d.supplier_patterns.find((s) => s.supplier_id === id)?.name ?? id} />
                <Bar isAnimationActive={false} dataKey="incident_count" name="Incidents" fill="#2563eb" radius={[4, 4, 0, 0]} maxBarSize={40} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Supplier anomaly detection</CardTitle><CardDescription>Latest delay rate vs baseline (z-score)</CardDescription></CardHeader>
          <CardContent className="space-y-2">
            {d.supplier_anomalies.map((a) => (
              <div key={a.supplier_id} className="flex items-start justify-between gap-3 rounded-lg border p-3">
                <div><p className="font-mono text-xs font-semibold">{a.supplier_id}</p><p className="mt-0.5 text-xs text-muted-foreground">{a.reason}</p></div>
                <div className="text-right">
                  <Badge variant={a.is_anomaly ? "danger" : a.method === "insufficient_data" ? "neutral" : "success"}>{a.is_anomaly ? humanize(a.severity) : a.method === "insufficient_data" ? "Insufficient data" : "Normal"}</Badge>
                  {a.z_score !== null && <p className="mt-1 text-[11px] tabular text-muted-foreground">z = {a.z_score}</p>}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card className="border-t-[3px] border-t-blue-500">
          <CardHeader><CardTitle className="flex items-center gap-2"><Lightbulb className="h-4 w-4 text-blue-600" />All prevention recommendations <Badge variant="info">Recommendation</Badge></CardTitle><CardDescription>Collected from every incident's learning output</CardDescription></CardHeader>
          <CardContent>
            <BulletList items={d.recommendations} empty="No recommendations recorded yet." marker="bg-blue-500" />
            <p className="mt-4 text-[11px] text-muted-foreground">Rules modified automatically: <strong>{d.rules_modified_automatically ? "yes" : "no"}</strong></p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

const weightSchema = z
  .object(Object.fromEntries(CRITERIA.map((k) => [k, z.coerce.number({ invalid_type_error: "Enter a number" }).min(0, "Min 0").max(100, "Max 100")])) as Record<CriterionKey, z.ZodNumber>)
  .refine((v) => Math.abs(Object.values(v).reduce((a, b) => a + b, 0) - 100) < 0.01, { message: "Weights must add up to 100%", path: ["root"] });
type WeightForm = Record<CriterionKey, number>;

function WeightsTab() {
  const weights = useWeights();
  const save = useSaveWeights();
  const form = useForm<WeightForm>({ resolver: zodResolver(weightSchema) });
  const values = form.watch();
  const total = useMemo(() => CRITERIA.reduce((s, k) => s + (Number(values[k]) || 0), 0), [values]);

  useEffect(() => {
    if (weights.data) form.reset(Object.fromEntries(CRITERIA.map((k) => [k, +(weights.data.weights[k] * 100).toFixed(2)])) as WeightForm);
  }, [weights.data]); // eslint-disable-line react-hooks/exhaustive-deps

  if (weights.isLoading) return <CardSkeleton rows={6} />;
  if (weights.isError || !weights.data) return <ErrorState error={weights.error} onRetry={() => weights.refetch()} />;

  const submit = form.handleSubmit((v) => save.mutate(Object.fromEntries(CRITERIA.map((k) => [k, +(v[k] / 100).toFixed(6)])) as CriterionMap));
  const rootError = (form.formState.errors as { root?: { message?: string } }).root?.message;
  const balanced = Math.abs(total - 100) < 0.01;

  return (
    <div className="grid gap-4 lg:grid-cols-[1.2fr_1fr]">
      <Card>
        <CardHeader><CardTitle>Decision scoring weights</CardTitle><CardDescription>Stored in business rules (source: {weights.data.source}). Saved via PUT /settings/decision-weights; they apply to the next decision run, not to past decisions.</CardDescription></CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            {CRITERIA.map((k) => (
              <div key={k} className="grid grid-cols-[1fr_110px] items-center gap-4">
                <div>
                  <Label htmlFor={k} className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: CRITERIA_COLORS[k] }} />{humanize(k)}</Label>
                  <input type="range" min={0} max={100} step={1} className="mt-2 w-full accent-blue-600" value={Number(values[k]) || 0} onChange={(e) => form.setValue(k, Number(e.target.value), { shouldDirty: true, shouldValidate: true })} aria-label={`${humanize(k)} slider`} />
                </div>
                <div>
                  <div className="relative"><Input id={k} type="number" step="0.5" min={0} max={100} className="pr-7 text-right tabular" {...form.register(k)} /><span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">%</span></div>
                  {form.formState.errors[k] && <p className="mt-1 text-[11px] text-red-600">{form.formState.errors[k]?.message}</p>}
                </div>
              </div>
            ))}
            <div className={`flex items-center justify-between rounded-lg border px-3 py-2 text-sm ${balanced ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-amber-200 bg-amber-50 text-amber-800"}`}>
              <span>Total</span><span className="font-semibold tabular">{num(total, 2)}%</span>
            </div>
            {rootError && <p className="text-xs text-red-600">{rootError}</p>}
            {save.isError && <Alert tone="danger" title="Backend rejected the weights">{(save.error as Error).message}</Alert>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => form.reset()} disabled={!form.formState.isDirty || save.isPending}>Discard changes</Button>
              <Button type="submit" loading={save.isPending} disabled={!form.formState.isDirty}>Save weights</Button>
            </div>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Current saved weights</CardTitle><CardDescription>As returned by the backend (total {num(weights.data.total * 100, 2)}%)</CardDescription></CardHeader>
        <CardContent className="space-y-3">
          {CRITERIA.map((k) => (
            <div key={k}>
              <div className="flex justify-between text-xs"><span>{humanize(k)}</span><span className="font-semibold tabular">{pct(weights.data.weights[k], 1)}</span></div>
              <Progress value={weights.data.weights[k]} max={1} className="mt-1 h-2" color={CRITERIA_COLORS[k]} />
            </div>
          ))}
          <p className="pt-2 text-[11px] leading-relaxed text-muted-foreground">Each recovery option receives five 0–100 criterion scores; the backend multiplies each by its weight to produce the final score. React only displays the results.</p>
        </CardContent>
      </Card>
    </div>
  );
}

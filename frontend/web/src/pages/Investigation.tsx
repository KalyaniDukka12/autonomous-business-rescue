import { Link } from "react-router-dom";
import { CheckCircle2, FileSearch, HelpCircle, Lightbulb } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { axisProps, gridProps, tooltipStyle } from "@/components/chartTheme";
import { DataTable } from "@/components/DataTable";
import { IncidentPicker, useIncidentRoute } from "@/components/IncidentPicker";
import { BulletList, KeyValue, KeyValueGrid } from "@/components/KeyValue";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/States";
import { SourceBadge, StatusBadge } from "@/components/StatusBadge";
import { WorkflowActions } from "@/components/WorkflowActions";
import { WorkflowTimeline } from "@/components/WorkflowTimeline";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { NAV_ITEMS } from "@/config/navigation";
import { useIncident, useTable } from "@/hooks/queries";
import { formatDate, humanize, money, num, pct } from "@/lib/format";

export default function InvestigationPage() {
  const { incidentId, incidents } = useIncidentRoute("/investigation", (r) => !!r.investigation);
  const incident = useIncident(incidentId);
  const suppliers = useTable("suppliers");
  const pos = useTable("purchase_orders");
  const warehouses = useTable("warehouses");
  const inc = incident.data;
  const inv = inc?.investigation;

  const header = (
    <PageHeader title="Investigation" description={NAV_ITEMS[2].description} actions={<IncidentPicker basePath="/investigation" value={incidentId} />} />
  );
  if (incidents.isError) return <>{header}<ErrorState error={incidents.error} onRetry={() => incidents.refetch()} /></>;
  if (!incidents.isLoading && !incidents.data?.rows.length) return <>{header}<EmptyState title="No incidents yet" description="Trigger a demo scenario from the Overview page." /></>;
  if (incident.isLoading || !inc) return <>{header}{incident.isError ? <ErrorState error={incident.error} /> : <PageSkeleton />}</>;

  const supplier = suppliers.data?.find((s) => s.id === inc.supplier_id);
  const po = pos.data?.find((p) => p.id === inc.purchase_order_id);
  const whName = (id: string) => warehouses.data?.find((w) => w.id === id)?.name ?? id;
  const anomaly = inc.detection_evidence?.supplier_anomaly;
  const threshold = inc.detection_evidence?.threshold_rule;

  return (
    <div>
      {header}
      <div className="mb-4 flex flex-wrap items-center gap-2 text-xs">
        <Link to={`/incidents/${inc.id}`} className="font-mono font-semibold text-primary hover:underline">{inc.id}</Link>
        <StatusBadge status={inc.status} />
        <span className="text-muted-foreground">{inc.customer_name} · {inc.product_name}</span>
      </div>

      {!inv ? (
        <EmptyState icon={FileSearch} title="No investigation yet" description="The Investigation agent runs as part of the rescue workflow. Run it to build cited evidence and a shortage calculation." action={<WorkflowActions incidentId={inc.id} workflow={inc.workflow} />} />
      ) : (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
                <div><CardTitle>Root-cause narrative</CardTitle><CardDescription className="mt-1">Worded from verified facts only</CardDescription></div>
                <SourceBadge source={inv.narrative_source} />
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-[15px] leading-relaxed text-slate-800">{inv.root_cause_narrative?.summary ?? "No narrative returned."}</p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div><p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Contributing factors</p><BulletList items={inv.root_cause_narrative?.contributing_factors} marker="bg-amber-500" /></div>
                  <div><p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Unknowns</p><BulletList items={inv.root_cause_narrative?.unknowns} marker="bg-slate-400" /></div>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Confidence</CardTitle><CardDescription>Calibrated by the agent from data completeness</CardDescription></CardHeader>
              <CardContent>
                <p className="text-4xl font-semibold tabular text-foreground">{pct(inv.confidence)}</p>
                <Progress value={inv.confidence} max={1} className="mt-3 h-2" barClassName={inv.confidence >= 0.8 ? "bg-emerald-500" : inv.confidence >= 0.5 ? "bg-amber-500" : "bg-red-500"} />
                <div className="mt-5 space-y-2">
                  {threshold && <RiskRow label={`Rule ${threshold.rule}`} ok={!threshold.breached} detail={threshold.breached ? `${threshold.observed_delay_days} d delay > ${threshold.limit_days} d limit` : "Within limit"} />}
                  {anomaly && <RiskRow label="Supplier anomaly" ok={!anomaly.is_anomaly} detail={anomaly.is_anomaly ? `${humanize(anomaly.severity)} · z=${anomaly.z_score}` : anomaly.method === "insufficient_data" ? "Insufficient data" : "Normal"} />}
                  <RiskRow label="Shortage" ok={inv.shortage_quantity === 0} detail={`${inv.shortage_quantity} units uncovered`} />
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <EvidenceColumn title="Verified facts" icon={CheckCircle2} tone="emerald" items={inv.confirmed_facts} />
            <EvidenceColumn title="Inferences" icon={Lightbulb} tone="blue" items={inv.inferred_conclusions} />
            <EvidenceColumn title="Unknown / unverified" icon={HelpCircle} tone="amber" items={[...inv.missing_information, ...inv.unverified_assumptions]} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Shortage calculation</CardTitle><CardDescription>One inventory snapshot, computed by the backend inventory service</CardDescription></CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <Stat label="Requirement" value={inv.shortage_assessment.requirement} />
                  <Stat label={`Local available (${inv.shortage_assessment.destination})`} value={inv.shortage_assessment.local_available} />
                  <Stat label="Transferable" value={inv.shortage_assessment.transferable} />
                  <Stat label="Shortage" value={inv.shortage_assessment.shortage} highlight />
                </div>
                <p className="rounded-md bg-slate-50 px-3 py-2 font-mono text-[11px] text-slate-600">
                  shortage = max(0, {inv.shortage_assessment.requirement} − {inv.shortage_assessment.local_available} − {inv.shortage_assessment.transferable}) = {inv.shortage_assessment.shortage}
                  <span className="ml-2 font-sans text-[10px] text-slate-400">(values from the backend)</span>
                </p>
                <div>
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Transfer legs</p>
                  {inv.shortage_assessment.transfer_legs.length ? inv.shortage_assessment.transfer_legs.map((l, i) => (
                    <div key={i} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                      <span><span className="font-mono">{l.source}</span> → <span className="font-mono">{l.destination}</span> · {l.quantity} units · {l.lead_days ?? "—"} d</span>
                      <span className="font-semibold tabular">{money(l.cost)}</span>
                    </div>
                  )) : <p className="text-xs text-muted-foreground">No transferable stock in other warehouses.</p>}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader><CardTitle>Warehouse stock</CardTitle><CardDescription>Inventory snapshot for {inv.inventory_snapshot.product_id}</CardDescription></CardHeader>
              <CardContent>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={Object.entries(inv.inventory_snapshot.stocks).map(([id, s]) => ({ name: id, ...s }))} margin={{ left: -16, right: 8 }}>
                    <CartesianGrid {...gridProps} />
                    <XAxis dataKey="name" {...axisProps} />
                    <YAxis allowDecimals={false} {...axisProps} />
                    <Tooltip {...tooltipStyle} labelFormatter={(id) => whName(String(id))} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar isAnimationActive={false} dataKey="available" name="Available" stackId="a" fill="#10b981" maxBarSize={40} />
                    <Bar isAnimationActive={false} dataKey="reserved" name="Reserved" stackId="a" fill="#94a3b8" radius={[4, 4, 0, 0]} maxBarSize={40} />
                  </BarChart>
                </ResponsiveContainer>
                <div className="mt-2 space-y-1">
                  {Object.entries(inv.inventory_snapshot.stocks).map(([id, s]) => (
                    <div key={id} className="flex items-center justify-between text-xs">
                      <span><span className="font-mono">{id}</span> <span className="text-muted-foreground">{whName(id)}</span></span>
                      <span className="tabular text-muted-foreground">on hand {s.on_hand} · reserved {s.reserved} · <span className="font-semibold text-foreground">available {s.available}</span></span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Supplier</CardTitle></CardHeader>
              <CardContent>
                {supplier ? (
                  <KeyValueGrid>
                    <KeyValue label="Supplier" value={`${supplier.name} (${supplier.id})`} className="col-span-2" />
                    <KeyValue label="Reliability" value={pct(supplier.reliability_score)} />
                    <KeyValue label="Lead time" value={`${supplier.lead_time_days} d`} />
                    <KeyValue label="Expedite premium" value={pct(supplier.expedite_premium_pct)} />
                    <KeyValue label="Active" value={supplier.active ? "Yes" : "No"} />
                  </KeyValueGrid>
                ) : <p className="text-xs text-muted-foreground">{inc.supplier_id ? "Loading supplier…" : "No supplier is linked to this incident (stock-only disruption)."}</p>}
                {anomaly && <p className="mt-4 rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-600">Anomaly check: {anomaly.reason} ({anomaly.samples} samples, method {anomaly.method})</p>}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Purchase order</CardTitle></CardHeader>
              <CardContent>
                {po ? (
                  <KeyValueGrid>
                    <KeyValue label="PO" value={po.id} mono />
                    <KeyValue label="Status" value={<StatusBadge status={po.status} />} />
                    <KeyValue label="Delay" value={`${po.delay_days} day(s)`} />
                    <KeyValue label="Quantity" value={num(po.quantity)} />
                    <KeyValue label="Ordered" value={formatDate(po.order_date)} />
                    <KeyValue label="Expected" value={formatDate(po.expected_delivery_date)} />
                  </KeyValueGrid>
                ) : <p className="text-xs text-muted-foreground">{inc.purchase_order_id ? "Loading purchase order…" : "No purchase order is linked to this incident."}</p>}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader><CardTitle>Evidence records</CardTitle><CardDescription>Every finding cites a source record</CardDescription></CardHeader>
            <CardContent className="px-0">
              <DataTable
                rows={inv.evidence}
                getRowId={(e) => `${e.source_type}-${e.record_id}-${e.finding.slice(0, 20)}`}
                pageSize={10}
                columns={[
                  { key: "type", header: "Source type", sortValue: (e) => e.source_type, cell: (e) => <Badge variant="neutral">{humanize(e.source_type)}</Badge> },
                  { key: "id", header: "Record ID", sortValue: (e) => e.record_id, cell: (e) => <span className="font-mono text-xs">{e.record_id}</span> },
                  { key: "finding", header: "Finding", cell: (e) => <span className="text-xs text-slate-700">{e.finding}</span> },
                ]}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Investigation process</CardTitle><CardDescription>Recorded workflow stages for this incident</CardDescription></CardHeader>
            <CardContent><WorkflowTimeline workflow={inc.workflow} incident={inc} /></CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

function RiskRow({ label, ok, detail }: { label: string; ok: boolean; detail: string }) {
  return (
    <div className="flex items-center justify-between gap-2 text-xs">
      <span className="flex items-center gap-2"><span className={`h-2 w-2 rounded-full ${ok ? "bg-emerald-500" : "bg-red-500"}`} />{label}</span>
      <span className="text-right text-muted-foreground">{detail}</span>
    </div>
  );
}

function Stat({ label, value, highlight }: { label: string; value: number; highlight?: boolean }) {
  return (
    <div className={`rounded-lg border p-3 ${highlight ? "border-red-200 bg-red-50" : "bg-slate-50/60"}`}>
      <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className={`mt-1 text-xl font-semibold tabular ${highlight ? "text-red-700" : ""}`}>{num(value)}</p>
    </div>
  );
}

const TONE = {
  emerald: "border-t-emerald-500 [&_svg]:text-emerald-600",
  blue: "border-t-blue-500 [&_svg]:text-blue-600",
  amber: "border-t-amber-500 [&_svg]:text-amber-600",
};

function EvidenceColumn({ title, icon: Icon, tone, items }: { title: string; icon: typeof CheckCircle2; tone: keyof typeof TONE; items: string[] }) {
  return (
    <Card className={`border-t-[3px] ${TONE[tone]}`}>
      <CardHeader className="flex-row items-center gap-2 space-y-0 pb-2"><Icon className="h-4 w-4" /><CardTitle>{title}</CardTitle><Badge variant="neutral" className="ml-auto">{items.length}</Badge></CardHeader>
      <CardContent><BulletList items={items} empty="Nothing recorded." marker={tone === "emerald" ? "bg-emerald-500" : tone === "blue" ? "bg-blue-500" : "bg-amber-500"} /></CardContent>
    </Card>
  );
}


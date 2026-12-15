import { useNavigate } from "react-router-dom";
import { AlertOctagon, AlertTriangle, CheckCircle2, ClipboardCheck, DollarSign, Layers } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { axisProps, gridProps, SEVERITY_COLORS, STATUS_COLORS, tooltipStyle, CHART_COLORS } from "@/components/chartTheme";
import { DataTable } from "@/components/DataTable";
import { MetricCard } from "@/components/MetricCard";
import { PageHeader } from "@/components/PageHeader";
import { ScenarioLauncher } from "@/components/ScenarioLauncher";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/States";
import { SeverityBadge, StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { NAV_ITEMS } from "@/config/navigation";
import { useAnomalies, useIncidents, usePendingApprovals, useSummary } from "@/hooks/queries";
import { compactMoney, humanize, money, parseUtc, pct, relativeTime } from "@/lib/format";
import type { IncidentRow } from "@/types/api";

function countBy(rows: IncidentRow[], key: "status" | "severity") {
  const map = new Map<string, number>();
  rows.forEach((r) => map.set(r[key], (map.get(r[key]) ?? 0) + 1));
  return [...map.entries()].map(([name, value]) => ({ name, value }));
}

export default function DashboardPage() {
  const navigate = useNavigate();
  const summary = useSummary();
  const incidents = useIncidents();
  const pending = usePendingApprovals();
  const anomalies = useAnomalies();
  const s = summary.data;
  const rows = incidents.data?.rows ?? [];
  const recent = [...rows].sort((a, b) => (parseUtc(b.created_at)?.getTime() ?? 0) - (parseUtc(a.created_at)?.getTime() ?? 0)).slice(0, 6);
  const statusData = countBy(rows, "status");
  const severityData = countBy(rows, "severity");
  const exposureData = rows.filter((r) => r.sla_penalty_per_day).map((r) => ({ name: r.id, value: r.sla_penalty_per_day!, status: r.status }));

  return (
    <div>
      <PageHeader title="Executive Overview" description={NAV_ITEMS[0].description} />

      {summary.isError ? (
        <ErrorState error={summary.error} onRetry={() => summary.refetch()} className="mb-6" />
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <MetricCard label="Total incidents" value={s?.total_incidents} icon={Layers} loading={summary.isLoading} hint={s && `${s.critical_count} critical · ${s.high_priority_count} high priority`} onClick={() => navigate("/incidents")} />
          <MetricCard label="Active incidents" value={s?.active_count} icon={AlertTriangle} tone="violet" loading={summary.isLoading} hint={s && `Avg priority ${s.average_rescue_priority_score}`} />
          <MetricCard label="Pending approvals" value={s?.pending_approvals} icon={ClipboardCheck} tone="warning" loading={summary.isLoading} hint="Workflows paused for a human" onClick={() => navigate("/approvals")} />
          <MetricCard label="Resolved / executed" value={s?.resolved_count} icon={CheckCircle2} tone="success" loading={summary.isLoading} hint="Simulated rescue executed" />
          <MetricCard label="Escalated" value={s?.escalated_count} icon={AlertOctagon} tone="danger" loading={summary.isLoading} hint="No feasible plan or 2 rejections" />
          <MetricCard label="SLA exposure / day" value={s ? compactMoney(s.total_financial_exposure) : undefined} icon={DollarSign} tone="neutral" loading={summary.isLoading} hint={s && `${money(s.total_financial_exposure)} across open incidents`} />
        </div>
      )}

      <div className="mt-6"><ScenarioLauncher /></div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2 2xl:grid-cols-4">
        <ChartCard title="Incidents by status" description="Count of incidents per workflow status" loading={incidents.isLoading} empty={!rows.length}>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie isAnimationActive={false} data={statusData} dataKey="value" nameKey="name" innerRadius={52} outerRadius={82} paddingAngle={2} stroke="none">
                {statusData.map((d, i) => <Cell key={d.name} fill={STATUS_COLORS[d.name] ?? CHART_COLORS[i % CHART_COLORS.length]} />)}
              </Pie>
              <Tooltip {...tooltipStyle} formatter={(v: number, n: string) => [v, humanize(n)]} />
            </PieChart>
          </ResponsiveContainer>
          <Legend items={statusData.map((d, i) => ({ label: humanize(d.name), value: d.value, color: STATUS_COLORS[d.name] ?? CHART_COLORS[i % CHART_COLORS.length] }))} />
        </ChartCard>

        <ChartCard title="Incidents by severity" description="Severity assigned at detection" loading={incidents.isLoading} empty={!rows.length}>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={severityData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
              <CartesianGrid {...gridProps} />
              <XAxis dataKey="name" {...axisProps} tickFormatter={humanize} />
              <YAxis allowDecimals={false} {...axisProps} />
              <Tooltip {...tooltipStyle} />
              <Bar isAnimationActive={false} dataKey="value" name="Incidents" radius={[4, 4, 0, 0]} maxBarSize={48}>
                {severityData.map((d) => <Cell key={d.name} fill={SEVERITY_COLORS[d.name] ?? "#64748b"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Supplier reliability" description="Reliability score per supplier (backend value)" loading={summary.isLoading} empty={!s?.supplier_reliability.length}>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={s?.supplier_reliability ?? []} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
              <CartesianGrid {...gridProps} horizontal={false} vertical />
              <XAxis type="number" domain={[0, 1]} tickFormatter={(v) => pct(v)} {...axisProps} />
              <YAxis type="category" dataKey="supplier_id" width={64} {...axisProps} />
              <Tooltip {...tooltipStyle} formatter={(v: number) => pct(v)} labelFormatter={(id) => s?.supplier_reliability.find((x) => x.supplier_id === id)?.name ?? id} />
              <Bar isAnimationActive={false} dataKey="score" name="Reliability" radius={[0, 4, 4, 0]} maxBarSize={22}>
                {(s?.supplier_reliability ?? []).map((d) => <Cell key={d.supplier_id} fill={d.score < 0.75 ? "#dc2626" : d.score < 0.9 ? "#f59e0b" : "#10b981"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="SLA penalty exposure" description="Contractual SLA penalty per day, per incident" loading={incidents.isLoading} empty={!exposureData.length}>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={exposureData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid {...gridProps} />
              <XAxis dataKey="name" {...axisProps} interval={0} angle={-30} textAnchor="end" height={44} />
              <YAxis tickFormatter={(v) => compactMoney(v)} {...axisProps} width={56} />
              <Tooltip {...tooltipStyle} formatter={(v: number) => [money(v), "SLA penalty / day"]} />
              <Bar isAnimationActive={false} dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={36}>
                {exposureData.map((d) => <Cell key={d.name} fill={STATUS_COLORS[d.status] ?? "#2563eb"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div><CardTitle>Recent incidents</CardTitle><CardDescription className="mt-1">Newest disruptions detected by the platform</CardDescription></div>
            <Button variant="ghost" size="sm" onClick={() => navigate("/incidents")}>View all</Button>
          </CardHeader>
          <CardContent className="px-0 pb-2">
            {incidents.isLoading ? <CardSkeleton rows={5} className="border-0 shadow-none" /> : incidents.isError ? <div className="px-5"><ErrorState error={incidents.error} onRetry={() => incidents.refetch()} /></div> : (
              <DataTable
                rows={recent}
                getRowId={(r) => r.id}
                onRowClick={(r) => navigate(`/incidents/${r.id}`)}
                pageSize={6}
                empty={<div className="px-5"><EmptyState title="No incidents yet" description="Trigger a demo scenario above to inject a disruption." /></div>}
                columns={[
                  { key: "id", header: "Incident", cell: (r) => <span className="font-mono text-xs font-medium">{r.id}</span> },
                  { key: "customer", header: "Customer", cell: (r) => <span className="text-[13px]">{r.customer_name ?? "—"}</span> },
                  { key: "product", header: "Product", cell: (r) => <span className="line-clamp-1 max-w-[220px] text-xs text-muted-foreground">{r.product_name ?? "—"}</span> },
                  { key: "severity", header: "Severity", cell: (r) => <SeverityBadge severity={r.severity} /> },
                  { key: "status", header: "Status", cell: (r) => <StatusBadge status={r.status} /> },
                ]}
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div><CardTitle>Pending approvals</CardTitle><CardDescription className="mt-1">Workflows waiting at the human gate</CardDescription></div>
            {!!pending.data?.total && <Badge variant="warning">{pending.data.total}</Badge>}
          </CardHeader>
          <CardContent className="space-y-2">
            {pending.isLoading ? <CardSkeleton rows={3} className="border-0 p-0 shadow-none" /> : pending.isError ? <ErrorState error={pending.error} /> : !pending.data?.rows.length ? (
              <EmptyState title="Nothing awaiting approval" description="Run a workflow to produce a recommendation." className="py-6" />
            ) : pending.data.rows.slice(0, 5).map((a) => (
              <button key={a.id} onClick={() => navigate(`/approvals/${a.id}`)} className="flex w-full items-center justify-between gap-3 rounded-lg border p-3 text-left transition hover:border-amber-300 hover:bg-amber-50/40">
                <div className="min-w-0">
                  <p className="truncate text-[13px] font-medium">{a.option_snapshot?.title ?? a.selected_option}</p>
                  <p className="text-[11px] text-muted-foreground"><span className="font-mono">{a.incident_id}</span> · {relativeTime(a.created_at)}</p>
                </div>
                <span className="shrink-0 text-sm font-semibold tabular">{money(a.option_snapshot?.cost)}</span>
              </button>
            ))}
          </CardContent>
        </Card>
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div><CardTitle>Recent agent activity</CardTitle><CardDescription className="mt-1">Last 20 audit events recorded by agents and humans</CardDescription></div>
            <Button variant="ghost" size="sm" onClick={() => navigate("/audit")}>Audit trail</Button>
          </CardHeader>
          <CardContent>
            {summary.isLoading ? <CardSkeleton rows={5} className="border-0 p-0 shadow-none" /> : !s?.recent_agent_timeline.length ? (
              <EmptyState title="No agent activity yet" className="py-6" />
            ) : (
              <ol className="relative space-y-3 border-l border-slate-200 pl-5">
                {s.recent_agent_timeline.slice(0, 8).map((a) => (
                  <li key={a.id} className="relative">
                    <span className="absolute -left-[25px] top-1 h-2.5 w-2.5 rounded-full border-2 border-card bg-primary" />
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[13px]">
                      <span className="font-medium">{humanize(a.agent)}</span>
                      <Badge variant="neutral" className="font-mono text-[10px]">{a.action}</Badge>
                      {a.incident_id && <button className="font-mono text-[11px] text-primary hover:underline" onClick={() => navigate(`/incidents/${a.incident_id}`)}>{a.incident_id}</button>}
                      <span className="ml-auto text-[11px] text-muted-foreground">{relativeTime(a.created_at)}</span>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Supplier anomaly watch</CardTitle><CardDescription>Statistical delay-rate anomalies (z-score)</CardDescription></CardHeader>
          <CardContent className="space-y-2">
            {anomalies.isLoading ? <CardSkeleton rows={3} className="border-0 p-0 shadow-none" /> : anomalies.isError ? <ErrorState error={anomalies.error} /> : (anomalies.data ?? []).map((a) => (
              <div key={a.supplier_id} className="rounded-lg border p-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-medium">{a.supplier_id}</span>
                  <Badge variant={a.is_anomaly ? "danger" : a.method === "insufficient_data" ? "neutral" : "success"}>{a.is_anomaly ? `${humanize(a.severity)} anomaly` : a.method === "insufficient_data" ? "Insufficient data" : "Normal"}</Badge>
                </div>
                <p className="mt-1 text-[11px] text-muted-foreground">{a.reason}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function ChartCard({ title, description, loading, empty, children }: { title: string; description: string; loading?: boolean; empty?: boolean; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader><CardTitle>{title}</CardTitle><CardDescription>{description}</CardDescription></CardHeader>
      <CardContent>
        {loading ? <div className="h-[250px] animate-pulse rounded-md bg-slate-100" /> : empty ? <EmptyState title="No data yet" className="h-[250px]" /> : children}
      </CardContent>
    </Card>
  );
}

function Legend({ items }: { items: { label: string; value: number; color: string }[] }) {
  return (
    <div className="mt-1 flex flex-wrap justify-center gap-x-3 gap-y-1">
      {items.map((i) => (
        <span key={i.label} className="flex items-center gap-1.5 text-[11px] text-slate-600">
          <span className="h-2 w-2 rounded-sm" style={{ background: i.color }} />{i.label} <span className="font-semibold tabular">{i.value}</span>
        </span>
      ))}
    </div>
  );
}

import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Layers } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Alert } from "@/components/Alert";
import { axisProps, gridProps, tooltipStyle } from "@/components/chartTheme";
import { KeyValue, KeyValueGrid } from "@/components/KeyValue";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState, PageSkeleton } from "@/components/States";
import { SeverityBadge, StatusBadge } from "@/components/StatusBadge";
import { IncidentLinks, WorkflowActions } from "@/components/WorkflowActions";
import { WorkflowTimeline } from "@/components/WorkflowTimeline";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useCrossLinks, useIncident } from "@/hooks/queries";
import { formatDateTime, humanize, money, num } from "@/lib/format";

export default function IncidentDetailPage() {
  const { incidentId } = useParams();
  const incident = useIncident(incidentId);
  const inc = incident.data;
  const links = useCrossLinks(incidentId, !!inc?.group_id);

  if (incident.isLoading) return <PageSkeleton />;
  if (incident.isError || !inc) return <ErrorState error={incident.error} onRetry={() => incident.refetch()} />;

  const ev = inc.detection_evidence;
  const components = Object.entries(ev?.priority_components ?? {}).map(([name, value]) => ({ name: humanize(name), value }));
  const wf = inc.workflow;

  return (
    <div>
      <Button asChild variant="ghost" size="sm" className="-ml-2 mb-2"><Link to="/incidents"><ArrowLeft /> All incidents</Link></Button>
      <PageHeader
        title={`${inc.id} · ${inc.title}`}
        description={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={inc.status} /><SeverityBadge severity={inc.severity} />{inc.scenario_id && <Badge variant="neutral">{inc.scenario_id}</Badge>}{inc.group_id && <Badge variant="info"><Layers className="h-3 w-3" /> {inc.group_id}</Badge>}</span>}
        actions={<WorkflowActions incidentId={inc.id} workflow={wf} />}
      />

      <div className="mb-4"><IncidentLinks incidentId={inc.id} approvalId={wf.pending_approval_id} /></div>

      <Card className="mb-4">
        <CardHeader><CardTitle>Agent workflow</CardTitle><CardDescription>Live state of the persistent LangGraph thread (GET /incidents/{"{id}"}/workflow)</CardDescription></CardHeader>
        <CardContent><WorkflowTimeline workflow={wf} incident={inc} showEvents /></CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Incident details</CardTitle></CardHeader>
          <CardContent>
            <KeyValueGrid>
              <KeyValue label="Customer" value={inc.customer_name} />
              <KeyValue label="Order" value={inc.order_id} mono />
              <KeyValue label="Due date" value={formatDateTime(inc.due_date)} />
              <KeyValue label="Product" value={inc.product_name} />
              <KeyValue label="Supplier" value={inc.supplier_name ?? "None linked"} />
              <KeyValue label="Purchase order" value={inc.purchase_order_id ?? "—"} mono />
              <KeyValue label="Priority score" value={num(inc.priority_score, 2)} />
              <KeyValue label="Shortage (units)" value={inc.shortage_quantity ?? "—"} />
              <KeyValue label="SLA penalty / day" value={money(inc.sla_penalty_per_day)} />
              <KeyValue label="Created" value={formatDateTime(inc.created_at)} />
              <KeyValue label="Resolved" value={formatDateTime(inc.resolved_at)} />
              <KeyValue label="Workflow thread" value={inc.workflow_thread_id ?? "—"} mono />
            </KeyValueGrid>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Priority score breakdown</CardTitle><CardDescription>Monitoring components, 0–25 each</CardDescription></CardHeader>
          <CardContent>
            {components.length ? (
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={components} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid {...gridProps} horizontal={false} vertical />
                  <XAxis type="number" domain={[0, 25]} {...axisProps} />
                  <YAxis type="category" dataKey="name" width={110} {...axisProps} />
                  <Tooltip {...tooltipStyle} />
                  <Bar isAnimationActive={false} dataKey="value" fill="#2563eb" radius={[0, 4, 4, 0]} maxBarSize={18} />
                </BarChart>
              </ResponsiveContainer>
            ) : <p className="text-xs text-muted-foreground">Available after the monitoring agent has scanned this incident.</p>}
          </CardContent>
        </Card>
      </div>

      {(ev?.supplier_anomaly?.is_anomaly || ev?.threshold_rule?.breached) && (
        <div className="mt-4 space-y-2">
          {ev?.threshold_rule?.breached && (
            <Alert tone="warning" title={`Threshold rule ${ev.threshold_rule.rule} breached`}>
              {ev.threshold_rule.purchase_order_id} delayed {ev.threshold_rule.observed_delay_days} day(s) against a limit of {ev.threshold_rule.limit_days} day(s).
            </Alert>
          )}
          {ev?.supplier_anomaly?.is_anomaly && (
            <Alert tone="danger" title={`Supplier anomaly (${humanize(ev.supplier_anomaly.severity)})`}>{ev.supplier_anomaly.reason}</Alert>
          )}
        </div>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Affected customer orders</CardTitle><CardDescription>{inc.orders.length > 1 ? "All orders in the consolidated group" : "Order linked to this incident"}</CardDescription></CardHeader>
          <CardContent className="px-0">
            <Table>
              <TableHeader><TableRow><TableHead>Incident</TableHead><TableHead>Order</TableHead><TableHead>Customer</TableHead><TableHead className="text-right">Qty</TableHead><TableHead className="text-right">Fulfilled</TableHead><TableHead className="text-right">SLA / day</TableHead><TableHead>Due</TableHead></TableRow></TableHeader>
              <TableBody>
                {inc.orders.map((o) => (
                  <TableRow key={o.incident_id}>
                    <TableCell><Link className="font-mono text-xs text-primary hover:underline" to={`/incidents/${o.incident_id}`}>{o.incident_id}</Link></TableCell>
                    <TableCell className="font-mono text-xs">{o.order_id}</TableCell>
                    <TableCell className="min-w-[150px] text-xs">{o.customer_name}</TableCell>
                    <TableCell className="text-right tabular">{o.quantity ?? "—"}</TableCell>
                    <TableCell className="text-right tabular">{o.fulfilled_quantity ?? "—"}</TableCell>
                    <TableCell className="text-right tabular">{money(o.sla_penalty_per_day)}</TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">{formatDateTime(o.due_date)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Cross-incident grouping</CardTitle><CardDescription>Why incidents were consolidated into one plan</CardDescription></CardHeader>
          <CardContent>
            {!inc.group_id ? <p className="text-xs text-muted-foreground">This incident is not part of a group.</p> : links.isLoading ? <p className="text-xs text-muted-foreground">Loading…</p> : links.isError ? <ErrorState error={links.error} /> : links.data && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className="text-muted-foreground">Members:</span>
                  {links.data.incident_ids.map((id) => <Link key={id} to={`/incidents/${id}`}><Badge variant={id === links.data!.lead_incident_id ? "default" : "outline"}>{id}{id === links.data!.lead_incident_id ? " · lead" : ""}</Badge></Link>)}
                </div>
                {links.data.shared_root_cause && <p className="text-xs">Shared root cause: <span className="font-mono">{links.data.shared_root_cause}</span></p>}
                <ul className="space-y-2">
                  {links.data.rationale.map((r, i) => (
                    <li key={i} className="rounded-md border bg-slate-50/60 p-2.5 text-xs"><Badge variant="neutral" className="mb-1 font-mono">{r.signal}</Badge><p>{r.detail}</p></li>
                  ))}
                </ul>
                {!!links.data.related_supplier_incident_ids?.length && <p className="text-[11px] text-muted-foreground">Related but not consolidated: {links.data.related_supplier_incident_ids.join(", ")}. {links.data.note}</p>}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

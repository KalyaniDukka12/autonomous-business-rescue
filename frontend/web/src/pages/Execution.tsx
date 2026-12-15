import { cn } from "@/lib/utils";
import { Link } from "react-router-dom";
import { Activity, AlertOctagon, ArrowRightLeft, Lock, PackageCheck, ShoppingCart } from "lucide-react";
import { Alert } from "@/components/Alert";
import { IncidentPicker, useIncidentRoute } from "@/components/IncidentPicker";
import { JsonBlock, KeyValue, KeyValueGrid } from "@/components/KeyValue";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/States";
import { SimulatedBadge, StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NAV_ITEMS } from "@/config/navigation";
import { useExecution, useIncident } from "@/hooks/queries";
import { elapsed, formatDate, formatDateTime, humanize, money, num } from "@/lib/format";
import type { ExecutionRun } from "@/types/api";

export default function ExecutionPage() {
  const { incidentId, incidents } = useIncidentRoute("/execution", (r) => !!r.execution);
  const incident = useIncident(incidentId);
  const execution = useExecution(incidentId);
  const inc = incident.data;
  const report = inc?.execution;
  const runs = execution.data?.runs ?? [];

  const header = <PageHeader title="Execution Center" description={NAV_ITEMS[5].description} actions={<IncidentPicker basePath="/execution" value={incidentId} />} />;
  if (incidents.isError) return <>{header}<ErrorState error={incidents.error} onRetry={() => incidents.refetch()} /></>;
  if (!incidents.isLoading && !incidents.data?.rows.length) return <>{header}<EmptyState title="No incidents yet" description="Trigger a demo scenario from the Overview page." /></>;
  if (incident.isLoading || execution.isLoading || !inc) return <>{header}{incident.isError ? <ErrorState error={incident.error} /> : <PageSkeleton />}</>;

  return (
    <div className="space-y-4">
      {header}
      <Alert tone="info" title="All execution is simulated">
        The Execution agent changes only the local demo database. No real purchase order, shipment, warehouse movement or email is produced.
      </Alert>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <Link to={`/incidents/${inc.id}`} className="font-mono font-semibold text-primary hover:underline">{inc.id}</Link>
        <StatusBadge status={inc.status} />
        <span className="text-muted-foreground">{inc.customer_name} · {inc.product_name}</span>
      </div>

      {execution.isError && <ErrorState error={execution.error} onRetry={() => execution.refetch()} />}

      {!report && !runs.length ? (
        inc.status === "ESCALATED" ? (
          <EmptyState icon={AlertOctagon} title="Not executed: incident escalated" description="No recovery plan was approved for execution. The escalation path drafted executive and customer communications instead." action={<Button asChild variant="outline" size="sm"><Link to={`/communications/${inc.id}`}>View escalation drafts</Link></Button>} />
        ) : (
          <EmptyState icon={Activity} title="Nothing executed yet" description={inc.workflow.paused_for_approval ? "The workflow is waiting for a human decision. Execution starts only after approval." : "Execution happens after a recovery plan is approved."}
            action={inc.workflow.pending_approval_id ? <Button asChild size="sm"><Link to={`/approvals/${inc.workflow.pending_approval_id}`}>Go to approval</Link></Button> : undefined} />
        )
      ) : (
        <>
          {report && (
            <Card>
              <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0">
                <div><CardTitle className="flex items-center gap-2">Execution summary <SimulatedBadge /></CardTitle><CardDescription className="mt-1">Report written by the Execution agent</CardDescription></div>
                <StatusBadge status={report.status} />
              </CardHeader>
              <CardContent className="space-y-4">
                <KeyValueGrid className="sm:grid-cols-4">
                  <KeyValue label="Execution ID" value={report.execution_id} mono />
                  <KeyValue label="Selected strategy" value={report.option_id} mono />
                  <KeyValue label="Rescue PO" value={report.purchase_order_id ?? "None (no purchase needed)"} mono />
                  <KeyValue label="Units reserved" value={num(report.reserved_quantity)} />
                  <KeyValue label="Estimated cost" value={money(report.estimated_cost)} />
                  <KeyValue label="Actual simulated cost" value={money(report.actual_cost)} />
                  <KeyValue label="Idempotent replay" value={report.idempotent ? "Yes, existing run returned" : "No"} />
                  <KeyValue label="Covers incidents" value={report.member_incident_ids?.join(", ")} />
                </KeyValueGrid>
                {report.estimated_cost !== undefined && report.actual_cost !== undefined && (
                  <CostCompare estimated={report.estimated_cost} actual={report.actual_cost} />
                )}
                {report.purchase_order_reused && <Alert tone="info">An existing rescue purchase order was reused instead of creating a duplicate.</Alert>}
                {report.error && <Alert tone="danger" title="Execution error">{String(report.error)}</Alert>}
              </CardContent>
            </Card>
          )}

          <div>
            <h2 className="mb-3 mt-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Execution runs ({runs.length})</h2>
            {runs.length ? <div className="space-y-4">{runs.map((r) => <RunCard key={r.id} run={r} />)}</div> : <EmptyState title="No execution runs recorded" />}
          </div>
        </>
      )}
    </div>
  );
}

function CostCompare({ estimated, actual }: { estimated: number; actual: number }) {
  const max = Math.max(estimated, actual, 1);
  return (
    <div className="rounded-lg bg-slate-50 p-3">
      <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Estimated vs actual (simulated)</p>
      {[["Estimated", estimated, "bg-blue-500"], ["Actual", actual, "bg-emerald-500"]].map(([label, v, color]) => (
        <div key={label as string} className="mb-1.5 grid grid-cols-[70px_1fr_100px] items-center gap-3 text-xs">
          <span className="text-muted-foreground">{label}</span>
          <div className="h-2 rounded-full bg-slate-200"><div className={`h-2 rounded-full ${color}`} style={{ width: `${((v as number) / max) * 100}%` }} /></div>
          <span className="text-right font-semibold tabular">{money(v as number)}</span>
        </div>
      ))}
    </div>
  );
}

function RunCard({ run }: { run: ExecutionRun }) {
  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0">
        <div>
          <CardTitle className="flex items-center gap-2 font-mono text-sm">{run.id} <SimulatedBadge /></CardTitle>
          <CardDescription className="mt-1">
            Approval <Link className="font-mono text-primary hover:underline" to={`/approvals/${run.approval_id}`}>{run.approval_id}</Link> · option <span className="font-mono">{run.option_id}</span> · started {formatDateTime(run.started_at)}
            {run.finished_at && <> · finished {formatDateTime(run.finished_at)} ({elapsed(run.started_at, run.finished_at)})</>}
          </CardDescription>
        </div>
        <StatusBadge status={run.status} />
      </CardHeader>
      <CardContent className="space-y-4">
        {run.error && <Alert tone="danger" title="Execution failed and was rolled back">{run.error}</Alert>}

        <div>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Steps</p>
          <ol className="space-y-1.5">
            {run.steps.map((s, i) => {
              const step = String(s.step ?? "step");
              const Icon = step === "transfer" ? ArrowRightLeft : step === "purchase_order" ? ShoppingCart : step === "reserve" ? Lock : PackageCheck;
              const { step: _omit, ...rest } = s;
              void _omit;
              return (
                <li key={i} className="flex items-start gap-3 rounded-md border px-3 py-2 text-xs">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700"><Icon className="h-3 w-3" /></span>
                  <span className="font-medium">{humanize(step)}</span>
                  <span className="flex flex-wrap gap-x-3 gap-y-0.5 text-muted-foreground">
                    {Object.entries(rest).map(([k, v]) => <span key={k}>{humanize(k)}: <span className="font-mono text-foreground">{typeof v === "number" && k.includes("cost") ? money(v) : String(v)}</span></span>)}
                  </span>
                </li>
              );
            })}
            {!run.steps.length && <p className="text-xs text-muted-foreground">No steps recorded.</p>}
          </ol>
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          <MiniTable className="lg:col-span-2" title="Rescue purchase orders" icon={ShoppingCart} empty="No purchase order created"
            head={["PO", "Supplier", "Qty", "Unit price", "Expected", "Status"]}
            rows={run.purchase_orders.map((p) => [<span className="font-mono">{p.id}</span>, p.supplier_id, num(p.quantity), money(p.unit_price), formatDate(p.expected_delivery_date), <StatusBadge status={p.status} />])} />
          <MiniTable title="Inventory transfers" icon={ArrowRightLeft} empty="No transfer"
            head={["From", "To", "Qty", "Cost", "Status"]}
            rows={run.transfers.map((t) => [t.source_warehouse_id, t.destination_warehouse_id, num(t.quantity), money(t.cost), <StatusBadge status={t.status} />])} />
          <MiniTable title="Stock reservations" icon={Lock} empty="No reservation"
            head={["Order", "Warehouse", "Qty", "Status"]}
            rows={run.reservations.map((r) => [<span className="font-mono">{r.order_id}</span>, r.warehouse_id, num(r.quantity), <StatusBadge status={r.status} />])} />
        </div>
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Raw run record</summary>
          <JsonBlock value={run} className="mt-2" />
        </details>
      </CardContent>
    </Card>
  );
}

function MiniTable({ title, icon: Icon, head, rows, empty, className }: { title: string; icon: typeof Lock; head: string[]; rows: React.ReactNode[][]; empty: string; className?: string }) {
  return (
    <div className={cn("min-w-0 rounded-lg border", className)}>
      <div className="flex items-center gap-2 border-b px-3 py-2 text-xs font-semibold"><Icon className="h-3.5 w-3.5 text-slate-500" />{title}<Badge variant="neutral" className="ml-auto">{rows.length}</Badge></div>
      {rows.length ? (
        <Table>
          <TableHeader><TableRow>{head.map((h) => <TableHead key={h} className="h-8 px-2">{h}</TableHead>)}</TableRow></TableHeader>
          <TableBody>{rows.map((r, i) => <TableRow key={i}>{r.map((c, j) => <TableCell key={j} className="whitespace-nowrap px-2 py-2 text-xs">{c}</TableCell>)}</TableRow>)}</TableBody>
        </Table>
      ) : <p className="px-3 py-4 text-xs text-muted-foreground">{empty}</p>}
    </div>
  );
}

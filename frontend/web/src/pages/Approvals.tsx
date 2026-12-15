import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowRight, CheckCircle2, ClipboardCheck, Clock, History, Loader2, ShieldAlert, XCircle } from "lucide-react";
import { ApiError, errorMessage } from "@/api/client";
import { Alert } from "@/components/Alert";
import { ApproveDialog, RejectDialog } from "@/components/DecisionForms";
import { BulletList, KeyValue, KeyValueGrid } from "@/components/KeyValue";
import { OptionCard } from "@/components/OptionCard";
import { PageHeader } from "@/components/PageHeader";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/States";
import { StatusBadge } from "@/components/StatusBadge";
import { WorkflowActions } from "@/components/WorkflowActions";
import { WorkflowTimeline } from "@/components/WorkflowTimeline";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { NAV_ITEMS } from "@/config/navigation";
import { useApprove, useReject } from "@/hooks/mutations";
import { useApproval, useApprovals, useIncident } from "@/hooks/queries";
import { formatDateTime, humanize, money, num, pct, relativeTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Approval, DecideResult } from "@/types/api";
import { toast } from "sonner";

export default function ApprovalsPage() {
  const { approvalId } = useParams();
  const navigate = useNavigate();
  const [tab, setTab] = useState<"PENDING" | "ALL">("PENDING");
  const list = useApprovals(tab === "PENDING" ? { status: "PENDING" } : {});
  const rows = list.data?.rows ?? [];

  useEffect(() => {
    if (!approvalId && tab === "PENDING" && rows.length) navigate(`/approvals/${rows[0].id}`, { replace: true });
  }, [approvalId, rows, tab, navigate]);

  return (
    <div>
      <PageHeader title="Human Approval Center" description={NAV_ITEMS[4].description} />
      <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
        <Card className="h-fit lg:sticky lg:top-20">
          <CardHeader className="pb-3">
            <Tabs value={tab} onValueChange={(v) => setTab(v as "PENDING" | "ALL")}>
              <TabsList className="w-full">
                <TabsTrigger value="PENDING" className="flex-1"><Clock /> Pending</TabsTrigger>
                <TabsTrigger value="ALL" className="flex-1"><History /> All requests</TabsTrigger>
              </TabsList>
            </Tabs>
          </CardHeader>
          <CardContent className="max-h-[70vh] space-y-2 overflow-y-auto scrollbar-thin">
            {list.isLoading ? <CardSkeleton rows={4} className="border-0 p-0 shadow-none" /> : list.isError ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> : !rows.length ? (
              <EmptyState icon={ClipboardCheck} title={tab === "PENDING" ? "No pending approvals" : "No approval requests yet"} description="A request appears when a workflow pauses at the human approval gate." className="py-8" />
            ) : rows.map((a) => <ApprovalListItem key={a.id} approval={a} active={a.id === approvalId} />)}
          </CardContent>
        </Card>

        <div className="min-w-0">
          {approvalId ? <ApprovalDetail approvalId={approvalId} /> : (
            <EmptyState icon={ClipboardCheck} title="Select an approval request" description="Pending requests are workflows paused at the human approval gate. Execution has not started for any of them." />
          )}
        </div>
      </div>
    </div>
  );
}

function ApprovalListItem({ approval: a, active }: { approval: Approval; active: boolean }) {
  return (
    <Link
      to={`/approvals/${a.id}`}
      className={cn("block rounded-lg border p-3 transition-all hover:border-primary/40", active ? "border-primary/60 bg-accent/60 ring-1 ring-primary/20" : "bg-card")}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[11px] text-muted-foreground">{a.id}</span>
        <StatusBadge status={a.status} />
      </div>
      <p className="mt-1 line-clamp-2 text-[13px] font-medium leading-snug">{a.option_snapshot?.title ?? a.selected_option}</p>
      <div className="mt-1.5 flex items-center justify-between text-[11px] text-muted-foreground">
        <span className="font-mono">{a.incident_id}</span>
        <span className="font-semibold text-foreground tabular">{money(a.option_snapshot?.cost)}</span>
      </div>
      <p className="mt-0.5 text-[10px] text-muted-foreground">{relativeTime(a.created_at)}{a.rejection_count ? ` · ${a.rejection_count} prior rejection(s)` : ""}</p>
    </Link>
  );
}

function ApprovalDetail({ approvalId }: { approvalId: string }) {
  const approval = useApproval(approvalId);
  const a = approval.data;
  const incident = useIncident(a?.incident_id);
  const inc = incident.data;
  const approve = useApprove();
  const reject = useReject();
  const [result, setResult] = useState<DecideResult | null>(null);
  const [failure, setFailure] = useState<ApiError | Error | null>(null);

  useEffect(() => { setResult(null); setFailure(null); approve.reset(); reject.reset(); }, [approvalId]); // eslint-disable-line react-hooks/exhaustive-deps

  if (approval.isLoading) return <CardSkeleton rows={8} />;
  if (approval.isError || !a) return <ErrorState error={approval.error} onRetry={() => approval.refetch()} />;

  const busy = approve.isPending || reject.isPending;
  const option = a.option_snapshot;
  const dec = inc?.decision;
  const wf = inc?.workflow;
  const isLive = dec?.approval_id === a.id;
  const alternatives = isLive ? (dec?.options ?? []).filter((o) => o.option_id !== a.selected_option) : [];
  const previousRejections = (wf?.approval_history ?? []).filter((h) => h.status === "REJECTED" && h.approval_id !== a.id);
  const pending = a.status === "PENDING" && !result;

  const handle = async (fn: () => Promise<DecideResult>) => {
    setFailure(null);
    try {
      const r = await fn();
      setResult(r);
      toast.success(r.decision === "APPROVED" ? `Approved. Workflow resumed: ${r.status}.` : r.next_approval_id ? "Rejected. A re-scored recommendation is waiting for review." : `Rejected. Workflow status: ${r.status}.`);
      return r;
    } catch (e) {
      setFailure(e as Error);
      toast.error(errorMessage(e));
      throw e;
    }
  };

  return (
    <div className="space-y-4">
      <Card className="overflow-hidden">
        <div className={cn("h-1", a.status === "PENDING" ? "bg-amber-400" : a.status === "APPROVED" ? "bg-emerald-500" : a.status === "REJECTED" ? "bg-red-500" : "bg-slate-300")} />
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle className="text-lg">{option?.title ?? a.selected_option}</CardTitle>
              <StatusBadge status={a.status} />
            </div>
            <CardDescription className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="font-mono">{a.id}</span>
              <Link to={`/incidents/${a.incident_id}`} className="font-mono text-primary hover:underline">{a.incident_id}</Link>
              <span>Requested {formatDateTime(a.created_at)}</span>
              {a.decided_at && <span>Decided {formatDateTime(a.decided_at)}</span>}
            </CardDescription>
          </div>
          {option && (
            <div className="text-right">
              <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Estimated financial impact</p>
              <p className="text-2xl font-semibold tabular">{money(option.cost)}</p>
            </div>
          )}
        </CardHeader>
        <CardContent>
          <KeyValueGrid className="sm:grid-cols-4">
            <KeyValue label="Customer" value={inc?.customer_name} />
            <KeyValue label="Product" value={inc?.product_name} />
            <KeyValue label="Shortage" value={inc?.shortage_quantity !== undefined ? `${inc?.shortage_quantity ?? "—"} units` : "—"} />
            <KeyValue label="SLA penalty / day" value={money(inc?.sla_penalty_per_day)} />
            <KeyValue label="Workflow thread" value={a.workflow_thread_id} mono />
            <KeyValue label="Prior rejections" value={a.rejection_count} />
            <KeyValue label="Incident status" value={inc ? <StatusBadge status={inc.status} /> : "—"} />
            <KeyValue label="Workflow status" value={wf ? <StatusBadge status={wf.status} /> : "—"} />
          </KeyValueGrid>
        </CardContent>
      </Card>

      {inc?.status === "ESCALATED" && <Alert tone="danger" title="Incident escalated">{dec?.escalation_reason ?? "The workflow escalated this incident (no feasible option, or two rejections)."}</Alert>}

      {/* ---------- action panel ---------- */}
      {pending && (
        <Card className="border-amber-200 bg-gradient-to-br from-amber-50/80 to-white">
          <CardContent className="p-5">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-amber-100 text-amber-700"><ShieldAlert className="h-5 w-5" /></div>
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-amber-950">Human decision required</p>
                <p className="mt-0.5 text-xs leading-relaxed text-amber-900/80">
                  {wf?.paused_for_approval && wf.pending_approval_id === a.id
                    ? "The workflow is paused at the approval gate and its state is checkpointed. Nothing has been executed. Your decision resumes the same LangGraph thread."
                    : "This request is still pending, but the workflow is not currently waiting on it. The backend will reject a decision with HTTP 409; restart the workflow if needed."}
                </p>
                <div className="mt-4 flex flex-col gap-2 sm:flex-row">
                  <ApproveDialog option={option} disabled={busy} onSubmit={(notes) => handle(() => approve.mutateAsync({ approvalId: a.id, notes }))} />
                  <RejectDialog rejectionCount={a.rejection_count || (wf?.rejection_count ?? 0)} disabled={busy} onSubmit={(reason) => handle(() => reject.mutateAsync({ approvalId: a.id, reason }))} />
                </div>
                {busy && (
                  <p className="mt-3 flex items-center gap-2 text-xs text-amber-900">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> Recording the decision and resuming the workflow. Agents are running; this can take up to two minutes with a local LLM.
                  </p>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {failure && <DecisionFailure error={failure} incidentId={a.incident_id} onRefresh={() => approval.refetch()} />}
      {result && <DecisionOutcome result={result} />}

      {!pending && !result && a.status !== "PENDING" && (
        <Alert tone={a.status === "APPROVED" ? "success" : a.status === "REJECTED" ? "danger" : "info"} title={`${humanize(a.status)}${a.decided_at ? ` on ${formatDateTime(a.decided_at)}` : ""}`}
          action={a.status === "APPROVED" ? <Button asChild size="sm" variant="outline"><Link to={`/execution/${a.incident_id}`}>View execution <ArrowRight /></Link></Button> : undefined}>
          {a.reviewer_notes ? <>Reviewer notes: “{a.reviewer_notes}”</> : a.status === "SUPERSEDED" ? "This request was superseded when the workflow was restarted." : "No reviewer notes."}
        </Alert>
      )}

      {wf && (
        <Card>
          <CardHeader><CardTitle>Workflow state</CardTitle><CardDescription>From the persisted LangGraph checkpoint</CardDescription></CardHeader>
          <CardContent><WorkflowTimeline workflow={wf} incident={inc} /></CardContent>
        </Card>
      )}

      <div className="grid gap-4 xl:grid-cols-[1fr_1fr]">
        <div>
          <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">Proposed recovery option</h3>
          {option ? <div className="pt-2"><OptionCard option={option} recommended={isLive && dec?.recommended_option === option.option_id} /></div> : <EmptyState title="No option snapshot" />}
        </div>
        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle>Decision justification</CardTitle><CardDescription>{isLive ? "Deterministic reasons from the Decision agent" : "This approval belongs to an earlier decision round"}</CardDescription></CardHeader>
            <CardContent className="space-y-3">
              {isLive && dec ? (
                <>
                  <BulletList items={dec.winning_reasons} marker="bg-primary" />
                  {dec.cost_warning && <Alert tone="warning">{dec.cost_warning}</Alert>}
                  {dec.expedite_vs_penalty && <p className="rounded-md bg-slate-50 p-3 text-xs leading-relaxed">{dec.expedite_vs_penalty.verdict}</p>}
                </>
              ) : <p className="text-xs text-muted-foreground">{option?.description}</p>}
            </CardContent>
          </Card>
          {option && (
            <Card>
              <CardHeader><CardTitle>Risk assessment</CardTitle><CardDescription>Backend-computed risk indicators for this option</CardDescription></CardHeader>
              <CardContent>
                <KeyValueGrid>
                  <KeyValue label="Risk points" value={num(option.risk_points)} />
                  <KeyValue label="Operational risk score" value={num(option.scores.operational_risk, 1)} />
                  <KeyValue label="Supplier reliability" value={pct(option.reliability)} />
                  <KeyValue label="Late days" value={option.late_days} />
                  <KeyValue label="On-time share" value={pct(option.on_time_fraction)} />
                  <KeyValue label="Partial shipment" value={option.plan?.partial_shipment ? "Yes" : "No"} />
                </KeyValueGrid>
                {option.plan?.reservation_preview && Object.keys(option.plan.reservation_preview).length > 0 && (
                  <p className="mt-4 text-xs text-muted-foreground">Reservation preview: {Object.entries(option.plan.reservation_preview).map(([o, q]) => `${o} → ${q} units`).join(", ")}</p>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {alternatives.length > 0 && (
        <div>
          <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">Alternative options ({alternatives.length})</h3>
          <div className="grid gap-4 md:grid-cols-2">{alternatives.map((o) => <OptionCard key={o.option_id} option={o} compact note={dec?.tradeoff_narrative?.option_notes[o.option_id]} />)}</div>
        </div>
      )}

      {previousRejections.length > 0 && (
        <Card className="border-red-100">
          <CardHeader><CardTitle className="flex items-center gap-2"><XCircle className="h-4 w-4 text-red-500" />Previous rejections</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {previousRejections.map((h) => (
              <div key={h.approval_id} className="rounded-md border border-red-100 bg-red-50/40 p-3 text-xs">
                <p><span className="font-mono font-semibold">{h.option}</span> rejected {formatDateTime(h.decided_at)}</p>
                <p className="mt-1 text-slate-700">“{h.reviewer_notes ?? "No reason recorded"}”</p>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {wf && wf.approval_history.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Approval history</CardTitle><CardDescription>Every decision round for plan owner {wf.plan_owner_incident_id}</CardDescription></CardHeader>
          <CardContent className="px-0">
            <Table>
              <TableHeader><TableRow><TableHead>Approval</TableHead><TableHead>Option</TableHead><TableHead>Status</TableHead><TableHead>Notes</TableHead><TableHead>Requested</TableHead><TableHead>Decided</TableHead></TableRow></TableHeader>
              <TableBody>
                {wf.approval_history.map((h) => (
                  <TableRow key={h.approval_id} className={h.approval_id === a.id ? "bg-blue-50/50" : undefined}>
                    <TableCell><Link to={`/approvals/${h.approval_id}`} className="font-mono text-xs text-primary hover:underline">{h.approval_id}</Link></TableCell>
                    <TableCell className="font-mono text-[11px]">{h.option}</TableCell>
                    <TableCell><StatusBadge status={h.status} /></TableCell>
                    <TableCell className="max-w-[240px] text-xs text-slate-600">{h.reviewer_notes || "—"}</TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">{formatDateTime(h.created_at)}</TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">{formatDateTime(h.decided_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function DecisionFailure({ error, incidentId, onRefresh }: { error: Error; incidentId: string; onRefresh: () => void }) {
  const api = error instanceof ApiError ? error : null;
  if (api?.isWorkflowUnavailable) {
    return (
      <Alert tone="danger" title="Workflow unavailable (HTTP 409)" action={<WorkflowActions incidentId={incidentId} workflow={{ exists: true }} />}>
        {api.message}
      </Alert>
    );
  }
  if (api?.isConflict) {
    return (
      <Alert tone="warning" title="Already decided (HTTP 409)" action={<Button size="sm" variant="outline" onClick={onRefresh}>Reload</Button>}>
        {api.message} The backend prevented a duplicate decision; nothing was executed twice.
      </Alert>
    );
  }
  if (api?.code === "timeout") {
    return <Alert tone="warning" title="Request timed out">{api.message}</Alert>;
  }
  return <Alert tone="danger" title={api ? `Decision failed (HTTP ${api.status || "network"})` : "Decision failed"}>{error.message}</Alert>;
}

function DecisionOutcome({ result }: { result: DecideResult }) {
  if (result.decision === "REJECTED") {
    return (
      <Alert tone="info" title={result.next_approval_id ? "Rejected: options re-scored" : `Rejected: workflow ${humanize(result.status)}`}
        action={result.next_approval_id ? <Button asChild size="sm"><Link to={`/approvals/${result.next_approval_id}`}>Review new recommendation <ArrowRight /></Link></Button> : undefined}>
        {result.next_approval_id
          ? <>The Decision agent excluded the rejected option and created approval <span className="font-mono">{result.next_approval_id}</span>.</>
          : "No new approval was created. The incident has been escalated; see Communications for escalation drafts."}
      </Alert>
    );
  }
  const ex = result.execution;
  return (
    <Card className="border-emerald-200">
      <CardHeader className="flex-row items-center gap-2 space-y-0">
        <CheckCircle2 className="h-5 w-5 text-emerald-600" />
        <div><CardTitle>Approved: workflow resumed and finished ({humanize(result.status)})</CardTitle><CardDescription className="mt-1">Results returned by the backend after the LangGraph thread resumed</CardDescription></div>
      </CardHeader>
      <CardContent className="grid gap-3 md:grid-cols-3">
        <OutcomeBox title="Execution (simulated)" to={`/execution/${result.incident_id}`}>
          {ex ? (
            <>
              <StatusBadge status={ex.status} />
              <p className="mt-2 text-xs">PO: <span className="font-mono">{ex.purchase_order_id ?? "none"}</span></p>
              <p className="text-xs">Estimated {money(ex.estimated_cost)} · actual {money(ex.actual_cost)}</p>
              <p className="text-xs">{ex.transfers?.length ?? 0} transfer(s) · {ex.reserved_quantity ?? 0} units reserved</p>
              {ex.error && <p className="mt-1 text-xs text-red-600">{String(ex.error)}</p>}
            </>
          ) : <p className="text-xs text-muted-foreground">No execution report returned.</p>}
        </OutcomeBox>
        <OutcomeBox title="Communication drafts" to={`/communications/${result.incident_id}`}>
          {result.communications?.length ? result.communications.map((c) => (
            <p key={c.audience} className="flex items-center justify-between text-xs"><span>{humanize(c.audience)}</span><StatusBadge status={c.status} /></p>
          )) : <p className="text-xs text-muted-foreground">No drafts returned.</p>}
        </OutcomeBox>
        <OutcomeBox title="Learning" to="/learning">
          {result.learning ? (
            <>
              <p className="text-xs">Recorded as <span className="font-mono">{result.learning.history_id}</span></p>
              <p className="text-xs">{result.learning.similar_incidents.length} similar past case(s)</p>
              <p className="text-xs">{result.learning.recommendations.length} prevention recommendation(s)</p>
            </>
          ) : <p className="text-xs text-muted-foreground">No learning report returned.</p>}
        </OutcomeBox>
      </CardContent>
    </Card>
  );
}

function OutcomeBox({ title, to, children }: { title: string; to: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col rounded-lg border bg-emerald-50/30 p-3">
      <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{title}</p>
      <div className="flex-1 space-y-1">{children}</div>
      <Link to={to} className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">Open <ArrowRight className="h-3 w-3" /></Link>
    </div>
  );
}

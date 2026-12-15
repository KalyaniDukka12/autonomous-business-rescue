import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronRight, ClipboardList, Search } from "lucide-react";
import { DataTable } from "@/components/DataTable";
import { JsonBlock } from "@/components/KeyValue";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { NAV_ITEMS } from "@/config/navigation";
import { useAudit, useIncidents } from "@/hooks/queries";
import { formatDateTime, humanize, parseUtc } from "@/lib/format";
import type { AuditLog } from "@/types/api";

const AGENT_TONE: Record<string, "info" | "violet" | "warning" | "success" | "danger" | "neutral" | "default"> = {
  monitoring: "info", cross_incident: "info", investigation: "violet", decision: "default", human_approval: "warning", human_review: "warning",
  execution: "success", communication: "neutral", learning: "violet", orchestrator: "danger", data: "neutral",
};

function errorOf(a: AuditLog): string | null {
  const d = a.details ?? {};
  const e = (d as Record<string, unknown>).error ?? (d as Record<string, unknown>).reason;
  return a.action.includes("FAIL") || a.action.includes("ESCALAT") || (d as Record<string, unknown>).error ? (e !== undefined && e !== null ? String(e) : a.action) : null;
}

export default function AuditTrailPage() {
  const [incidentId, setIncidentId] = useState("");
  const [order, setOrder] = useState<"desc" | "asc">("desc");
  const [agent, setAgent] = useState("");
  const [action, setAction] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const incidents = useIncidents();
  // incident_id + order are applied by the backend; the rest in the browser.
  const audit = useAudit({ incident_id: incidentId || undefined, order });
  const logs = audit.data?.rows ?? [];

  const agents = useMemo(() => [...new Set(logs.map((l) => l.agent))].sort(), [logs]);
  const actions = useMemo(() => [...new Set(logs.filter((l) => !agent || l.agent === agent).map((l) => l.action))].sort(), [logs, agent]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const fromT = from ? new Date(`${from}T00:00:00`).getTime() : null;
    const toT = to ? new Date(`${to}T23:59:59.999`).getTime() : null;
    return logs.filter((l) => {
      if (agent && l.agent !== agent) return false;
      if (action && l.action !== action) return false;
      const t = parseUtc(l.created_at)?.getTime() ?? 0;
      if (fromT !== null && t < fromT) return false;
      if (toT !== null && t > toT) return false;
      if (q && ![l.agent, l.action, l.incident_id ?? "", JSON.stringify(l.details)].some((v) => v.toLowerCase().includes(q))) return false;
      return true;
    });
  }, [logs, agent, action, from, to, search]);

  const toggle = (id: number) => setExpanded((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const active = incidentId || agent || action || from || to || search;

  return (
    <div>
      <PageHeader title="Audit Trail" description={NAV_ITEMS[8].description} />
      <Card>
        <div className="grid gap-3 border-b p-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
          <div className="relative sm:col-span-2 lg:col-span-4 xl:col-span-2">
            <Label className="mb-1 block">Search</Label>
            <Search className="pointer-events-none absolute bottom-2.5 left-2.5 h-4 w-4 text-muted-foreground" />
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Agent, action, incident or detail text…" className="pl-8" />
          </div>
          <div><Label className="mb-1 block">Incident <span className="text-muted-foreground">(server)</span></Label>
            <Select value={incidentId} onChange={(e) => setIncidentId(e.target.value)}>
              <option value="">All incidents</option>
              {(incidents.data?.rows ?? []).map((r) => <option key={r.id} value={r.id}>{r.id}</option>)}
            </Select>
          </div>
          <div><Label className="mb-1 block">Agent</Label>
            <Select value={agent} onChange={(e) => { setAgent(e.target.value); setAction(""); }}>
              <option value="">All agents</option>
              {agents.map((a) => <option key={a} value={a}>{humanize(a)}</option>)}
            </Select>
          </div>
          <div><Label className="mb-1 block">Action</Label>
            <Select value={action} onChange={(e) => setAction(e.target.value)}>
              <option value="">All actions</option>
              {actions.map((a) => <option key={a} value={a}>{a}</option>)}
            </Select>
          </div>
          <div><Label className="mb-1 block">From</Label><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
          <div><Label className="mb-1 block">To</Label><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2 text-xs text-muted-foreground">
          <span>{filtered.length} of {logs.length} loaded event(s){audit.data && audit.data.total > logs.length ? ` (backend total ${audit.data.total}; newest 500 loaded)` : ""}</span>
          <div className="flex items-center gap-2">
            <Select value={order} onChange={(e) => setOrder(e.target.value as "asc" | "desc")} className="w-40" aria-label="Order">
              <option value="desc">Newest first</option>
              <option value="asc">Oldest first</option>
            </Select>
            {active && <Button variant="ghost" size="sm" onClick={() => { setIncidentId(""); setAgent(""); setAction(""); setFrom(""); setTo(""); setSearch(""); }}>Clear filters</Button>}
          </div>
        </div>
        {audit.isLoading ? <TableSkeleton rows={8} /> : audit.isError ? <div className="p-4"><ErrorState error={audit.error} onRetry={() => audit.refetch()} /></div> : (
          <DataTable
            rows={filtered}
            getRowId={(r) => String(r.id)}
            pageSize={20}
            onRowClick={(r) => toggle(r.id)}
            renderExpanded={(r) => (expanded.has(r.id) ? <JsonBlock value={r.details} /> : null)}
            rowClassName={(r) => (errorOf(r) ? "bg-red-50/40" : undefined)}
            empty={<div className="p-4"><EmptyState icon={ClipboardList} title={logs.length ? "No events match the filters" : "No audit events yet"} description={logs.length ? "Adjust or clear the filters." : "Agent and human actions appear here as soon as a scenario is triggered."} /></div>}
            columns={[
              { key: "x", header: "", cell: (r) => (expanded.has(r.id) ? <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" /> : <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />), className: "w-6 pr-0" },
              { key: "time", header: "Timestamp", sortValue: (r) => parseUtc(r.created_at)?.getTime(), cell: (r) => <span className="whitespace-nowrap font-mono text-[11px] text-slate-600">{formatDateTime(r.created_at)}</span> },
              { key: "incident", header: "Incident", sortValue: (r) => r.incident_id, cell: (r) => r.incident_id ? <Link onClick={(e) => e.stopPropagation()} to={`/incidents/${r.incident_id}`} className="font-mono text-xs text-primary hover:underline">{r.incident_id}</Link> : <span className="text-muted-foreground">—</span> },
              { key: "agent", header: "Agent", sortValue: (r) => r.agent, cell: (r) => <Badge variant={AGENT_TONE[r.agent] ?? "neutral"}>{humanize(r.agent)}</Badge> },
              { key: "action", header: "Action", sortValue: (r) => r.action, cell: (r) => <span className="font-mono text-[11px] font-medium">{r.action}</span> },
              { key: "flag", header: "Flag", cell: (r) => errorOf(r) ? <Badge variant="danger">{r.action.includes("ESCALAT") ? "Escalation" : "Error"}</Badge> : <span className="text-muted-foreground">—</span> },
              { key: "details", header: "Details", cell: (r) => <DetailsPreview log={r} /> },
            ]}
          />
        )}
      </Card>
    </div>
  );
}

function DetailsPreview({ log }: { log: AuditLog }) {
  const entries = Object.entries(log.details ?? {}).slice(0, 4);
  const err = errorOf(log);
  return (
    <div className="max-w-xl space-y-0.5">
      {err && <p className="text-[11px] font-medium text-red-700">{err}</p>}
      <p className="line-clamp-2 text-[11px] text-muted-foreground">
        {entries.map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ") || "—"}
      </p>
    </div>
  );
}

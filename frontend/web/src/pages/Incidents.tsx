import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Layers, Search } from "lucide-react";
import { DataTable } from "@/components/DataTable";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/States";
import { SeverityBadge, StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { NAV_ITEMS } from "@/config/navigation";
import { useIncidents } from "@/hooks/queries";
import { formatDateTime, humanize, num, parseUtc } from "@/lib/format";

/** Incident status values written by the backend agents (see API_MAPPING.md §3.1). */
const STATUSES = ["DETECTED", "INVESTIGATED", "AWAITING_APPROVAL", "EXECUTED", "ESCALATED"];
const SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];

export default function IncidentsPage() {
  const navigate = useNavigate();
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [search, setSearch] = useState("");
  // status and severity are filtered by the backend (GET /incidents?status=&severity=)
  const incidents = useIncidents({ status: status || undefined, severity: severity || undefined });

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const all = incidents.data?.rows ?? [];
    if (!q) return all;
    return all.filter((r) =>
      [r.id, r.customer_name, r.product_name, r.supplier_name, r.order_id, r.group_id, r.title].some((v) => v?.toLowerCase().includes(q)),
    );
  }, [incidents.data, search]);

  return (
    <div>
      <PageHeader title="Incident Management" description={NAV_ITEMS[1].description} />
      <Card>
        <div className="flex flex-col gap-2 border-b p-3 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search incident, customer, product, supplier, order…" className="pl-8" />
          </div>
          <Select value={status} onChange={(e) => setStatus(e.target.value)} className="sm:w-48" aria-label="Status filter">
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </Select>
          <Select value={severity} onChange={(e) => setSeverity(e.target.value)} className="sm:w-40" aria-label="Severity filter">
            <option value="">All severities</option>
            {SEVERITIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </Select>
          {(status || severity || search) && <Button variant="ghost" size="sm" onClick={() => { setStatus(""); setSeverity(""); setSearch(""); }}>Clear</Button>}
        </div>
        {incidents.isLoading ? <TableSkeleton /> : incidents.isError ? (
          <div className="p-4"><ErrorState error={incidents.error} onRetry={() => incidents.refetch()} /></div>
        ) : (
          <>
            <DataTable
              rows={rows}
              getRowId={(r) => r.id}
              onRowClick={(r) => navigate(`/incidents/${r.id}`)}
              pageSize={12}
              initialSort={{ key: "id", dir: "asc" }}
              empty={<div className="p-4"><EmptyState title={incidents.data?.total ? "No incidents match the filters" : "No incidents yet"} description={incidents.data?.total ? "Change or clear the filters." : "Trigger a demo scenario from the Overview page."} /></div>}
              columns={[
                { key: "id", header: "Incident", sortValue: (r) => r.id, cell: (r) => <span className="font-mono text-xs font-semibold text-primary">{r.id}</span> },
                { key: "customer", header: "Customer", sortValue: (r) => r.customer_name, cell: (r) => <div><p className="text-[13px] font-medium">{r.customer_name ?? "—"}</p><p className="font-mono text-[11px] text-muted-foreground">{r.order_id}</p></div> },
                { key: "supplier", header: "Supplier", sortValue: (r) => r.supplier_name, cell: (r) => <span className="text-xs">{r.supplier_name ?? <span className="text-muted-foreground">None linked</span>}</span> },
                { key: "product", header: "Product", sortValue: (r) => r.product_name, cell: (r) => <span className="line-clamp-2 max-w-[220px] text-xs text-slate-600">{r.product_name ?? "—"}</span> },
                { key: "priority", header: "Priority", sortValue: (r) => r.priority_score, cell: (r) => <span className="font-semibold tabular">{num(r.priority_score, 1)}</span>, className: "text-right", headerClassName: "text-right" },
                { key: "severity", header: "Severity", sortValue: (r) => SEVERITIES.indexOf(r.severity), cell: (r) => <SeverityBadge severity={r.severity} /> },
                { key: "shortage", header: "Shortage", sortValue: (r) => r.shortage_quantity, cell: (r) => <span className="tabular">{r.shortage_quantity ?? "—"}</span>, className: "text-right", headerClassName: "text-right" },
                { key: "status", header: "Status", sortValue: (r) => r.status, cell: (r) => <StatusBadge status={r.status} /> },
                { key: "group", header: "Group", sortValue: (r) => r.group_id, cell: (r) => r.group_id ? <Badge variant="info"><Layers className="h-3 w-3" />{r.group_id}</Badge> : <span className="text-muted-foreground">—</span> },
                { key: "created", header: "Created", sortValue: (r) => parseUtc(r.created_at)?.getTime(), cell: (r) => <span className="whitespace-nowrap text-xs text-muted-foreground">{formatDateTime(r.created_at)}</span> },
              ]}
            />
            <div className="border-t px-3 py-2 text-[11px] text-muted-foreground">{rows.length} of {incidents.data?.total ?? 0} incident(s) · total from X-Total-Count</div>
          </>
        )}
      </Card>
    </div>
  );
}

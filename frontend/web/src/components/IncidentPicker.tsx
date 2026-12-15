import { useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Select } from "@/components/ui/select";
import { useIncidents } from "@/hooks/queries";
import type { IncidentRow } from "@/types/api";

/**
 * Resolves the incident shown by an incident-scoped page from the URL (/page/:incidentId).
 * Without an id, it redirects to the first incident matching `prefer` (or the first incident).
 */
export function useIncidentRoute(basePath: string, prefer?: (row: IncidentRow) => boolean) {
  const { incidentId } = useParams();
  const navigate = useNavigate();
  const incidents = useIncidents();
  const rows = incidents.data?.rows;

  useEffect(() => {
    if (incidentId || !rows?.length) return;
    const target = (prefer && rows.find(prefer)) || rows[0];
    navigate(`${basePath}/${target.id}`, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [incidentId, rows, basePath, navigate]);

  return { incidentId, incidents };
}

export function IncidentPicker({ basePath, value, describe }: { basePath: string; value?: string; describe?: (row: IncidentRow) => string }) {
  const navigate = useNavigate();
  const { data, isLoading } = useIncidents();
  const rows = data?.rows ?? [];
  return (
    <Select
      className="w-full sm:w-80"
      value={value ?? ""}
      disabled={isLoading || !rows.length}
      onChange={(e) => navigate(`${basePath}/${e.target.value}`)}
      aria-label="Select incident"
    >
      {!value && <option value="">{isLoading ? "Loading incidents…" : rows.length ? "Select an incident" : "No incidents"}</option>}
      {rows.map((r) => (
        <option key={r.id} value={r.id}>
          {r.id} · {r.customer_name ?? r.title} · {describe ? describe(r) : r.status.replace(/_/g, " ").toLowerCase()}
        </option>
      ))}
    </Select>
  );
}

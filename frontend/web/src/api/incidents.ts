import { endpoints } from "./endpoints";
import { get, getPaged, post } from "./client";
import type { CrossLinks, DashboardSummary, Health, IncidentDetail, IncidentRow, ScanResult } from "@/types/api";

export interface IncidentFilters {
  status?: string;
  severity?: string;
  supplier_id?: string;
  type?: string;
}

export const incidentsApi = {
  health: () => get<Health>(endpoints.health),
  summary: () => get<DashboardSummary>(endpoints.dashboardSummary),
  list: (filters: IncidentFilters = {}) => getPaged<IncidentRow>(endpoints.incidents, { ...filters, limit: 500 }),
  detail: (id: string) => get<IncidentDetail>(endpoints.incident(id)),
  crossLinks: (id: string) => get<CrossLinks>(endpoints.incidentCrossLinks(id)),
  scan: () => post<ScanResult>(endpoints.incidentScan, undefined, { long: true }),
};

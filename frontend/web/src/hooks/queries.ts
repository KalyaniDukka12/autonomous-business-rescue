import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { approvalsApi } from "@/api/approvals";
import { auditApi } from "@/api/audit";
import { decisionsApi } from "@/api/decisions";
import { executionApi } from "@/api/execution";
import { incidentsApi, type IncidentFilters } from "@/api/incidents";
import { learningApi } from "@/api/learning";
import { scenariosApi } from "@/api/scenarios";
import { workflowApi } from "@/api/workflow";
import type { DataTables } from "@/types/api";
import { qk } from "./queryKeys";

export const useHealth = () =>
  useQuery({ queryKey: qk.health, queryFn: incidentsApi.health, refetchInterval: 30_000, retry: 0, staleTime: 10_000 });

export const useSummary = () => useQuery({ queryKey: qk.summary, queryFn: incidentsApi.summary });

export const useIncidents = (filters: IncidentFilters = {}) =>
  useQuery({ queryKey: qk.incidents(filters), queryFn: () => incidentsApi.list(filters) , placeholderData: keepPreviousData });

export const useIncident = (id: string | undefined) =>
  useQuery({ queryKey: qk.incident(id ?? ""), queryFn: () => incidentsApi.detail(id!), enabled: !!id });

export const useWorkflow = (id: string | undefined) =>
  useQuery({ queryKey: qk.workflow(id ?? ""), queryFn: () => workflowApi.status(id!), enabled: !!id });

export const useCrossLinks = (id: string | undefined, enabled = true) =>
  useQuery({ queryKey: qk.crossLinks(id ?? ""), queryFn: () => incidentsApi.crossLinks(id!), enabled: !!id && enabled });

export const useExecution = (id: string | undefined) =>
  useQuery({ queryKey: qk.execution(id ?? ""), queryFn: () => executionApi.details(id!), enabled: !!id });

export const useApprovals = (params: { status?: string; incident_id?: string } = {}, enabled = true) =>
  useQuery({ queryKey: qk.approvals(params), queryFn: () => approvalsApi.list(params), enabled , placeholderData: keepPreviousData });

export const usePendingApprovals = () =>
  useQuery({ queryKey: qk.approvals({ status: "PENDING" }), queryFn: () => approvalsApi.list({ status: "PENDING" }), refetchInterval: 30_000 });

export const useHistory = () => useQuery({ queryKey: qk.history, queryFn: () => learningApi.history() });
export const useInsights = () => useQuery({ queryKey: qk.insights, queryFn: learningApi.insights });
export const useAnomalies = () => useQuery({ queryKey: qk.anomalies, queryFn: learningApi.anomalies });
export const useWeights = () => useQuery({ queryKey: qk.weights, queryFn: decisionsApi.weights });

export const useAudit = (params: { incident_id?: string; order?: "asc" | "desc" } = {}) =>
  useQuery({ queryKey: qk.audit(params), queryFn: () => auditApi.list(params) , placeholderData: keepPreviousData });

export function useTable<K extends keyof DataTables>(table: K) {
  return useQuery({ queryKey: qk.table(table), queryFn: () => scenariosApi.table(table), staleTime: 60_000 });
}

export const useApproval = (id: string | undefined) =>
  useQuery({ queryKey: qk.approval(id ?? ""), queryFn: () => approvalsApi.detail(id!), enabled: !!id });

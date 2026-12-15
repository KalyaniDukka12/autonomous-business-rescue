/** Every backend route used by the frontend (paths are relative to VITE_API_BASE_URL = …/api/v1). */
const enc = encodeURIComponent;

export const endpoints = {
  health: "/health",
  dashboardSummary: "/dashboard/summary",
  incidents: "/incidents",
  incidentScan: "/incidents/scan",
  incident: (id: string) => `/incidents/${enc(id)}`,
  incidentRun: (id: string) => `/incidents/${enc(id)}/run`,
  incidentWorkflow: (id: string) => `/incidents/${enc(id)}/workflow`,
  incidentCrossLinks: (id: string) => `/incidents/${enc(id)}/cross-links`,
  incidentExecution: (id: string) => `/incidents/${enc(id)}/execution`,
  incidentCommunication: (id: string, audience: string) => `/incidents/${enc(id)}/communications/${enc(audience)}`,
  whatIf: "/simulation/what-if",
  approvals: "/approvals",
  approval: (id: string) => `/approvals/${enc(id)}`,
  approve: (id: string) => `/approvals/${enc(id)}/approve`,
  reject: (id: string) => `/approvals/${enc(id)}/reject`,
  knowledgeHistory: "/knowledge/history",
  knowledgeInsights: "/knowledge/insights",
  decisionWeights: "/settings/decision-weights",
  auditLogs: "/audit-logs",
  supplierAnomalies: "/suppliers/anomalies",
  dataValidate: "/data/validate",
  dataTable: (table: string) => `/data/${enc(table)}`,
  dataReset: "/data/reset",
  triggerScenario: (id: string) => `/data/trigger-scenario/${enc(id)}`,
} as const;

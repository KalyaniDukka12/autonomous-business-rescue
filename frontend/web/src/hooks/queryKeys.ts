export const qk = {
  health: ["health"] as const,
  summary: ["summary"] as const,
  incidents: (filters: object = {}) => ["incidents", filters] as const,
  incidentsAll: ["incidents"] as const,
  incident: (id: string) => ["incident", id] as const,
  workflow: (id: string) => ["workflow", id] as const,
  crossLinks: (id: string) => ["cross-links", id] as const,
  execution: (id: string) => ["execution", id] as const,
  approvals: (params: object = {}) => ["approvals", params] as const,
  approval: (id: string) => ["approval", id] as const,
  history: ["history"] as const,
  insights: ["insights"] as const,
  anomalies: ["anomalies"] as const,
  weights: ["weights"] as const,
  audit: (params: object = {}) => ["audit", params] as const,
  table: (name: string) => ["table", name] as const,
};

/** Query roots refreshed after any workflow-changing mutation (run / approve / reject). */
export const WORKFLOW_ROOTS = [
  "summary", "incidents", "incident", "workflow", "cross-links", "execution", "approvals", "approval",
  "audit", "history", "insights", "anomalies", "table",
];

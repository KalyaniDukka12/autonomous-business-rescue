/** Shared chart palette (validated categorical order, colour-blind friendly). */
export const CHART_COLORS = ["#2563eb", "#0d9488", "#d97706", "#7c3aed", "#db2777", "#475569", "#16a34a", "#dc2626"];

export const STATUS_COLORS: Record<string, string> = {
  DETECTED: "#3b82f6", INVESTIGATED: "#8b5cf6", AWAITING_APPROVAL: "#f59e0b", EXECUTED: "#10b981",
  COMPLETE: "#10b981", ESCALATED: "#ef4444", EXECUTION_FAILED: "#b91c1c", MONITORED: "#60a5fa",
};

export const SEVERITY_COLORS: Record<string, string> = { CRITICAL: "#dc2626", HIGH: "#f59e0b", MEDIUM: "#3b82f6", LOW: "#94a3b8" };

export const CRITERIA_COLORS: Record<string, string> = {
  cost_efficiency: "#2563eb",
  delivery_feasibility: "#0d9488",
  supplier_reliability: "#7c3aed",
  customer_impact: "#d97706",
  operational_risk: "#db2777",
};

export const axisProps = { stroke: "#94a3b8", fontSize: 11, tickLine: false, axisLine: false } as const;
export const gridProps = { stroke: "#e2e8f0", strokeDasharray: "3 3", vertical: false } as const;
export const tooltipStyle = {
  contentStyle: { borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12, boxShadow: "0 4px 12px rgb(15 23 42 / 0.08)" },
  cursor: { fill: "rgb(148 163 184 / 0.12)" },
} as const;

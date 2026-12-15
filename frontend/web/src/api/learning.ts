import { endpoints } from "./endpoints";
import { get, getPaged } from "./client";
import type { HistoryRow, Insights, SupplierAnomaly } from "@/types/api";

export const learningApi = {
  history: (supplierId?: string) => getPaged<HistoryRow>(endpoints.knowledgeHistory, { supplier_id: supplierId, limit: 500 }),
  insights: () => get<Insights>(endpoints.knowledgeInsights),
  anomalies: () => get<SupplierAnomaly[]>(endpoints.supplierAnomalies),
};

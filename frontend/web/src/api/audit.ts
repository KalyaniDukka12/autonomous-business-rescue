import { endpoints } from "./endpoints";
import { getPaged } from "./client";
import type { AuditLog } from "@/types/api";

export const auditApi = {
  /** Only incident_id is filtered server-side; agent/action/date filters run in the browser. */
  list: (params: { incident_id?: string; order?: "asc" | "desc" } = {}) =>
    getPaged<AuditLog>(endpoints.auditLogs, { order: "desc", ...params, limit: 500 }),
};

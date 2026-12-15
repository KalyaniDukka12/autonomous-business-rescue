import { endpoints } from "./endpoints";
import { get } from "./client";
import type { ExecutionDetails } from "@/types/api";

export const executionApi = {
  details: (incidentId: string) => get<ExecutionDetails>(endpoints.incidentExecution(incidentId)),
};

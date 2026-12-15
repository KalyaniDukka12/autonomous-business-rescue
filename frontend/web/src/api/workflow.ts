import { endpoints } from "./endpoints";
import { get, post } from "./client";
import type { RunResult, WorkflowStatus } from "@/types/api";

export const workflowApi = {
  status: (incidentId: string) => get<WorkflowStatus>(endpoints.incidentWorkflow(incidentId)),
  /** Runs the LangGraph workflow up to the human approval gate (or returns the existing thread). */
  run: (incidentId: string, restart = false) =>
    post<RunResult>(endpoints.incidentRun(incidentId), undefined, { params: { restart }, long: true }),
};

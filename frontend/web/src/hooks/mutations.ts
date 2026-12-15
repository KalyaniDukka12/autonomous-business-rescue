import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { approvalsApi } from "@/api/approvals";
import { errorMessage } from "@/api/client";
import { communicationsApi, type DraftEdit } from "@/api/communications";
import { decisionsApi } from "@/api/decisions";
import { incidentsApi } from "@/api/incidents";
import { scenariosApi } from "@/api/scenarios";
import { whatIfApi } from "@/api/whatif";
import { workflowApi } from "@/api/workflow";
import type { CriterionMap, WhatIfRequest } from "@/types/api";
import { qk, WORKFLOW_ROOTS } from "./queryKeys";

export function invalidateWorkflowData(client: QueryClient) {
  return client.invalidateQueries({ predicate: (q) => WORKFLOW_ROOTS.includes(String(q.queryKey[0])) });
}

export function useRunWorkflow() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ incidentId, restart }: { incidentId: string; restart?: boolean }) => workflowApi.run(incidentId, restart),
    onSuccess: (result) => {
      if (result.resumed_existing) toast.info(`Existing workflow returned for ${result.plan_owner_incident_id} (${result.status}). It was not re-run.`);
      else if (result.paused_for_approval) toast.success(`Workflow paused for human approval (${result.approval_id}).`);
      else toast.success(`Workflow finished with status ${result.status}.`);
    },
    onError: (e) => toast.error(errorMessage(e)),
    onSettled: () => invalidateWorkflowData(client),
  });
}

export function useApprove() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ approvalId, notes }: { approvalId: string; notes: string }) => approvalsApi.approve(approvalId, notes),
    onSettled: () => invalidateWorkflowData(client),
  });
}

export function useReject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ approvalId, reason }: { approvalId: string; reason: string }) => approvalsApi.reject(approvalId, reason),
    onSettled: () => invalidateWorkflowData(client),
  });
}

export function useEditDraft(incidentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ audience, edit }: { audience: string; edit: DraftEdit }) => communicationsApi.edit(incidentId, audience, edit),
    onSuccess: (draft) => toast.success(draft.status === "REVIEWED" ? "Draft marked as reviewed." : "Draft saved."),
    onError: (e) => toast.error(errorMessage(e)),
    onSettled: () => {
      client.invalidateQueries({ queryKey: ["incident"] });
      client.invalidateQueries({ queryKey: ["audit"] });
    },
  });
}

export function useSaveWeights() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (weights: CriterionMap) => decisionsApi.saveWeights(weights),
    onSuccess: () => toast.success("Decision weights saved. They apply to the next decision run."),
    onError: (e) => toast.error(errorMessage(e)),
    onSettled: () => {
      client.invalidateQueries({ queryKey: qk.weights });
      client.invalidateQueries({ queryKey: ["audit"] });
    },
  });
}

export function useTriggerScenario() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (scenarioId: string) => scenariosApi.trigger(scenarioId),
    onSuccess: (r) => toast.success(`${r.scenario_id} ready: ${r.incidents.map((i) => i.id).join(", ")}`),
    onError: (e) => toast.error(errorMessage(e)),
    onSettled: () => client.invalidateQueries(),
  });
}

export function useScan() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: incidentsApi.scan,
    onSuccess: (r) => toast.success(`Monitoring scan complete: ${r.incidents.length} incident(s) scored.`),
    onError: (e) => toast.error(errorMessage(e)),
    onSettled: () => client.invalidateQueries(),
  });
}

export function useResetData() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: scenariosApi.reset,
    onSuccess: (r) => toast.success(`Demo data reset. ${r.workflow_threads_purged} workflow thread(s) purged; validation ${r.validation.valid ? "passed" : "failed"}.`),
    onError: (e) => toast.error(errorMessage(e)),
    onSettled: () => client.invalidateQueries(),
  });
}

export function useWhatIf() {
  return useMutation({ mutationFn: (req: WhatIfRequest) => whatIfApi.compare(req) });
}

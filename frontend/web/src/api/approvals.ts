import { endpoints } from "./endpoints";
import { get, getPaged, post } from "./client";
import type { Approval, DecideResult } from "@/types/api";

export const approvalsApi = {
  list: (params: { status?: string; incident_id?: string } = {}) => getPaged<Approval>(endpoints.approvals, { ...params, limit: 500 }),
  detail: (id: string) => get<Approval>(endpoints.approval(id)),
  /** Records APPROVED and resumes the checkpointed LangGraph thread (execution → communication → learning). */
  approve: (id: string, reviewerNotes = "") => post<DecideResult>(endpoints.approve(id), { reviewer_notes: reviewerNotes }, { long: true }),
  /** Records REJECTED (reason ≥ 3 chars) and resumes the thread (re-scoring, or escalation after the 2nd rejection). */
  reject: (id: string, reason: string) => post<DecideResult>(endpoints.reject(id), { reason }, { long: true }),
};

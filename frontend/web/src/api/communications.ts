import { endpoints } from "./endpoints";
import { put } from "./client";
import type { CommunicationDraft } from "@/types/api";

export interface DraftEdit { subject: string; body: string; reviewed: boolean }

export const communicationsApi = {
  /** Edits a draft or marks it reviewed. The backend never sends messages. */
  edit: (incidentId: string, audience: string, edit: DraftEdit) =>
    put<CommunicationDraft>(endpoints.incidentCommunication(incidentId, audience), edit),
};

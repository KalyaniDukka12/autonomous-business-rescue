import { endpoints } from "./endpoints";
import { get, post } from "./client";
import type { DataTables, ResetResult, ScenarioTriggerResult } from "@/types/api";

export const scenariosApi = {
  trigger: (scenarioId: string) => post<ScenarioTriggerResult>(endpoints.triggerScenario(scenarioId), undefined, { long: true }),
  /** Purges every workflow checkpoint and reseeds the demo database. */
  reset: () => post<ResetResult>(endpoints.dataReset, undefined, { long: true }),
  validate: () => get<ResetResult["validation"]>(endpoints.dataValidate),
  table: async <K extends keyof DataTables>(table: K) =>
    (await get<{ table: string; rows: DataTables[K][] }>(endpoints.dataTable(table), { limit: 500 })).rows,
};

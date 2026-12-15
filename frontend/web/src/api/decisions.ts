import { endpoints } from "./endpoints";
import { get, put } from "./client";
import type { CriterionMap, WeightsResponse } from "@/types/api";

export const decisionsApi = {
  weights: () => get<WeightsResponse>(endpoints.decisionWeights),
  /** Backend validates that the weights sum to 1.0. */
  saveWeights: (weights: CriterionMap) => put<WeightsResponse>(endpoints.decisionWeights, weights),
};

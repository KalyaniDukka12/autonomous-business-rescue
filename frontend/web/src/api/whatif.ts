import { endpoints } from "./endpoints";
import { post } from "./client";
import type { WhatIfRequest, WhatIfResult } from "@/types/api";

export const whatIfApi = {
  compare: (request: WhatIfRequest) => post<WhatIfResult>(endpoints.whatIf, request),
};

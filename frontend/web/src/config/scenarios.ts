/** Display copy only. Scenario data and logic live in backend/app/data/seed_data.py. */
export interface ScenarioInfo {
  id: string;
  name: string;
  description: string;
}

export const SCENARIOS: ScenarioInfo[] = [
  { id: "SCENARIO_1", name: "VIP laptop order", description: "500 laptops due in 24 h, local stock short and the primary PO is 3 days late. Hybrid transfer + purchase rescue." },
  { id: "SCENARIO_2", name: "Cross-incident cascade", description: "One delayed purchase order starves three customer orders. Incidents are grouped into one plan and one approval." },
  { id: "SCENARIO_3", name: "Expedite vs SLA penalty", description: "Expediting from an alternative supplier versus waiting and absorbing the SLA penalty, with an arithmetic proof." },
  { id: "SCENARIO_4", name: "Warehouse rebalancing", description: "Stock exists in another warehouse. A pure inter-warehouse transfer, no purchase order." },
  { id: "SCENARIO_5", name: "Global stockout", description: "No feasible recovery option exists. The workflow escalates without a human approval step." },
];

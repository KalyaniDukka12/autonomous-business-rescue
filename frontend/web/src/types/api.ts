/** Types derived from verified backend responses (see docs/API_MAPPING.md §3). */

export type CriterionKey =
  | "cost_efficiency"
  | "delivery_feasibility"
  | "supplier_reliability"
  | "customer_impact"
  | "operational_risk";

export type CriterionMap = Record<CriterionKey, number>;

export interface ApiErrorBody {
  detail: string;
  code: string;
  details: Record<string, unknown>;
  request_id: string | null;
}

// ----- system ---------------------------------------------------------------
export interface Health {
  status: string;
  mode: string;
  database: string;
  workflow_store: string;
  llm: {
    configured_provider: string;
    active_provider: string;
    model: string;
    ollama_reachable: boolean;
    last_error: string | null;
  };
}

export interface AuditLog {
  id: number;
  incident_id: string | null;
  agent: string;
  action: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface DashboardSummary {
  total_incidents: number;
  open_incidents: number;
  active_count: number;
  pending_approvals: number;
  resolved_count: number;
  escalated_count: number;
  critical_count: number;
  high_priority_count: number;
  total_financial_exposure: number;
  average_rescue_priority_score: number;
  supplier_reliability: { supplier_id: string; name: string; score: number }[];
  recent_agent_timeline: AuditLog[];
}

// ----- incident blobs ---------------------------------------------------------
export interface SupplierAnomaly {
  supplier_id: string;
  samples: number;
  latest_delay_rate: number | null;
  baseline_mean: number | null;
  baseline_std: number | null;
  z_score: number | null;
  delta: number | null;
  method: string;
  is_anomaly: boolean;
  severity: string;
  reason: string;
}

export interface DetectionEvidence {
  shortage_quantity?: number;
  local_gap?: number;
  requirement?: number;
  threshold_rule?: {
    rule: string;
    limit_days?: number;
    purchase_order_id?: string | null;
    observed_delay_days?: number;
    breached: boolean;
  } | null;
  supplier_anomaly?: SupplierAnomaly | null;
  priority_components?: Record<string, number>;
  scanned_at?: string;
}

export interface TransferLeg {
  source: string;
  destination: string;
  quantity: number;
  unit_cost?: number;
  lead_days?: number;
  cost: number;
}

export interface ShortageAssessment {
  product_id: string;
  destination: string;
  requirement: number;
  local_available: number;
  local_gap: number;
  transferable: number;
  network_available: number;
  shortage: number;
  transfer_legs: TransferLeg[];
}

export interface InventorySnapshot {
  product_id: string;
  stocks: Record<string, { on_hand: number; reserved: number; available: number }>;
}

export interface EvidenceRecord {
  source_type: string;
  record_id: string;
  finding: string;
}

export interface Investigation {
  incident_id: string;
  confirmed_facts: string[];
  inferred_conclusions: string[];
  missing_information: string[];
  unverified_assumptions: string[];
  evidence: EvidenceRecord[];
  confidence: number;
  shortage_quantity: number;
  shortage_assessment: ShortageAssessment;
  inventory_snapshot: InventorySnapshot;
  root_cause_narrative: { summary: string; contributing_factors: string[]; unknowns: string[] } | null;
  narrative_source: string;
}

export interface OptionPlan {
  transfers: TransferLeg[];
  procurement: {
    supplier_id: string;
    supplier_name: string;
    quantity: number;
    unit_price: number;
    premium_pct: number;
    lead_days: number;
    total_cost: number;
  } | null;
  wait_purchase_order_id: string | null;
  partial_shipment: boolean;
  on_time_quantity: number;
  late_quantity: number;
  reservation_preview: Record<string, number>;
}

export interface DecisionOption {
  option_id: string;
  strategy: string;
  title: string;
  description: string;
  feasible: boolean;
  plan?: OptionPlan;
  cost_breakdown: { procurement: number; transfer: number; sla_penalty: number; total: number };
  cost: number;
  delivery_days: number;
  late_days: number;
  on_time_fraction: number;
  reliability: number;
  risk_points: number;
  supplier_id: string | null;
  transfer_quantity: number;
  transfer_warehouse_id: string | null;
  rescue_quantity: number;
  scores: CriterionMap;
  weighted_contributions: CriterionMap;
  total_score: number;
}

export interface ExpediteVsPenalty {
  expedite_option_id: string;
  expedite_total_cost: number;
  wait_option_id: string;
  wait_total_cost: number;
  sla_penalty_per_day: number;
  late_days_if_waiting: number;
  cost_difference: number;
  breakeven_delay_days: number | null;
  cheaper_option_id: string;
  verdict: string;
}

export interface Decision {
  incident_id: string;
  options: DecisionOption[];
  recommended_option: string | null;
  approval_id: string | null;
  escalation_required: boolean;
  escalation_reason: string | null;
  weights: CriterionMap;
  weights_source: string;
  winning_reasons: string[];
  expedite_vs_penalty: ExpediteVsPenalty | null;
  cost_warning: string | null;
  strategies_not_generated: { strategy: string; reason: string }[];
  excluded_options: { option_id: string; reason: string }[];
  shortage_assessment?: ShortageAssessment;
  inventory_snapshot?: InventorySnapshot;
  group_id: string | null;
  member_incident_ids: string[];
  tradeoff_narrative: { summary: string; option_notes: Record<string, string>; recommendation_rationale: string } | null;
  narrative_source: string;
  evaluated_at: string;
}

export interface ExecutionReport {
  status: string;
  execution_id?: string;
  option_id?: string;
  simulated?: boolean;
  purchase_order_id?: string | null;
  purchase_order_reused?: boolean;
  transfers?: { source: string; destination: string; quantity: number; cost: number }[];
  reservations?: { order_id: string; warehouse_id: string; quantity: number }[];
  reserved_quantity?: number;
  steps?: Record<string, unknown>[];
  idempotent?: boolean;
  estimated_cost?: number;
  actual_cost?: number;
  member_incident_ids?: string[];
  error?: string | null;
  [key: string]: unknown;
}

export type Audience = "customer" | "supplier" | "warehouse_operations" | "executive_leadership";

export interface CommunicationDraft {
  audience: Audience | string;
  subject: string;
  body: string;
  message?: string;
  source: string;
  status: string;
  edited: boolean;
  sent: boolean;
  generated_at?: string;
  updated_at?: string;
}

export interface SimilarIncident {
  history_id: string;
  similarity: number;
  supplier_id: string | null;
  product_id: string | null;
  summary: string;
  strategy: string | null;
  estimated_cost: number | null;
  actual_cost: number | null;
  resolution: string;
  outcome?: { delay_days?: number; on_time?: boolean } | null;
  resolution_hours: number | null;
}

export interface LearningReport {
  history_id: string;
  similar_incidents: SimilarIncident[];
  patterns: Record<string, number | null>;
  recommendations: string[];
  recommendation_source: string;
  recorded: {
    strategy: string | null;
    estimated_cost: number | null;
    actual_cost: number | null;
    resolution_hours: number | null;
    supplier_outcome?: Record<string, unknown> | null;
  };
  rules_modified: boolean;
}

// ----- incidents ---------------------------------------------------------------
export interface IncidentRow {
  id: string;
  scenario_id: string | null;
  order_id: string | null;
  supplier_id: string | null;
  product_id: string | null;
  purchase_order_id: string | null;
  group_id: string | null;
  root_cause_id: string | null;
  title: string;
  status: string;
  severity: string;
  priority_score: number;
  created_at: string;
  resolved_at: string | null;
  workflow_thread_id: string | null;
  detection_evidence: DetectionEvidence | null;
  investigation: Investigation | null;
  decision: Decision | null;
  execution: ExecutionReport | null;
  communications: CommunicationDraft[] | null;
  learning: LearningReport | null;
  escalation_required: boolean;
  customer_name: string | null;
  sla_penalty_per_day: number | null;
  due_date: string | null;
  product_name: string | null;
  supplier_name: string | null;
  shortage_quantity: number | null;
}

export interface IncidentGroup {
  id: string;
  supplier_id: string | null;
  product_id: string | null;
  purchase_order_id: string | null;
  fulfillment_warehouse_id: string | null;
  lead_incident_id: string | null;
  member_incident_ids: string[];
  rationale: unknown[];
  created_at: string;
}

export interface IncidentOrder {
  incident_id: string;
  order_id: string;
  customer_name: string;
  due_date: string;
  sla_penalty_per_day: number;
  quantity: number | null;
  fulfilled_quantity: number | null;
}

export interface TimelineEntry {
  agent: string;
  status: string;
  at: string;
}

export interface ApprovalHistoryEntry {
  approval_id: string;
  option: string;
  status: string;
  reviewer_notes: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface WorkflowStatus {
  incident_id: string;
  plan_owner_incident_id: string;
  group_id: string | null;
  thread_id: string;
  exists: boolean;
  paused_for_approval: boolean;
  next_nodes: string[];
  status: string;
  pending_approval_id: string | null;
  rejection_count: number;
  timeline: TimelineEntry[];
  approval_history: ApprovalHistoryEntry[];
}

export interface IncidentDetail extends IncidentRow {
  group: IncidentGroup | null;
  orders: IncidentOrder[];
  workflow: WorkflowStatus;
}

export interface CrossLinks {
  group_id: string | null;
  incident_ids: string[];
  lead_incident_id: string | null;
  shared_root_cause?: string | null;
  rationale: { signal: string; detail: string; incident_ids: string[] }[];
  related_supplier_incident_ids?: string[];
  note?: string;
}

export interface RunResult {
  incident_id: string;
  status: string;
  approval_id: string | null;
  decision: Decision | null;
  plan_owner_incident_id: string | null;
  group_id: string | null;
  resumed_existing: boolean;
  paused_for_approval: boolean;
}

// ----- approvals ---------------------------------------------------------------
export interface Approval {
  id: string;
  incident_id: string;
  status: string;
  selected_option: string;
  option_snapshot: DecisionOption | null;
  workflow_thread_id: string | null;
  reviewer_notes: string | null;
  rejection_count: number;
  created_at: string;
  decided_at: string | null;
}

export interface DecideResult {
  approval_id: string;
  decision: "APPROVED" | "REJECTED";
  incident_id: string;
  status: string | null;
  next_approval_id: string | null;
  execution: ExecutionReport | null;
  communications: CommunicationDraft[] | null;
  learning: LearningReport | null;
}

// ----- execution ---------------------------------------------------------------
export interface ExecutionRun {
  id: string;
  approval_id: string;
  incident_id: string;
  option_id: string;
  status: string;
  steps: Record<string, unknown>[];
  error: string | null;
  started_at: string;
  finished_at: string | null;
  transfers: {
    id: number;
    execution_id: string;
    product_id: string;
    source_warehouse_id: string;
    destination_warehouse_id: string;
    quantity: number;
    cost: number;
    status: string;
  }[];
  reservations: {
    id: number;
    execution_id: string;
    order_id: string;
    product_id: string;
    warehouse_id: string;
    quantity: number;
    status: string;
  }[];
  purchase_orders: PurchaseOrder[];
}

export interface ExecutionDetails {
  incident_id: string;
  runs: ExecutionRun[];
}

// ----- knowledge / settings ------------------------------------------------------
export interface HistoryRow {
  id: string;
  incident_id: string | null;
  supplier_id: string | null;
  product_id: string | null;
  summary: string;
  resolution: string;
  selected_strategy: string | null;
  estimated_cost: number | null;
  actual_cost: number | null;
  resolution_hours: number | null;
  supplier_outcome: Record<string, unknown> | null;
  resolved_at: string;
}

export interface Insights {
  supplier_patterns: {
    supplier_id: string;
    name: string;
    reliability: number;
    incident_count: number;
    average_delay_days: number | null;
    average_cost_variance: number | null;
  }[];
  supplier_anomalies: SupplierAnomaly[];
  recommendations: string[];
  rules_modified_automatically: boolean;
}

export interface WeightsResponse {
  weights: CriterionMap;
  source: string;
  total: number;
}

// ----- what-if -----------------------------------------------------------------
export interface WhatIfRequest {
  product_id: string;
  shortage_quantity: number;
  supplier_id?: string | null;
  warehouse_transfer_quantity: number;
  delay_days: number;
  split_quantity: number;
  sla_penalty_per_day: number;
}

export interface WhatIfResult {
  product_id: string;
  shortage_quantity: number;
  supplier_id: string | null;
  supplier_lead_days: number | null;
  supplier_capacity_sufficient: boolean;
  supplier_quantity: number;
  transfer_quantity: number;
  supplier_cost: number;
  transfer_cost: number;
  total_rescue_cost: number;
  sla_penalty_exposure: number;
  split_quantity: number;
  expedite_beats_penalty: boolean;
}

// ----- data tables -------------------------------------------------------------
export interface Product { id: string; name: string; unit_cost: number; category: string }
export interface Supplier {
  id: string;
  name: string;
  reliability_score: number;
  expedite_premium_pct: number;
  lead_time_days: number;
  active: boolean;
}
export interface SupplierProduct {
  id: number;
  supplier_id: string;
  product_id: string;
  lead_time_days: number;
  expedite_premium_pct: number;
  available_capacity: number;
}
export interface Warehouse { id: string; name: string; region: string }
export interface PurchaseOrder {
  id: string;
  supplier_id: string;
  product_id: string;
  quantity: number;
  order_date: string;
  expected_delivery_date: string;
  status: string;
  delay_days: number;
  purpose: string;
  unit_price: number | null;
  execution_id: string | null;
}

export interface DataTables {
  products: Product;
  suppliers: Supplier;
  supplier_products: SupplierProduct;
  warehouses: Warehouse;
  purchase_orders: PurchaseOrder;
}

export interface ScenarioTriggerResult {
  scenario_id: string;
  incidents: IncidentRow[];
}

export interface ResetResult {
  status: string;
  workflow_threads_purged: number;
  validation: { valid: boolean; checks: Record<string, boolean> };
}

export interface ScanResult {
  incidents: Record<string, unknown>[];
  supplier_anomalies: Record<string, unknown>[];
  priority_score: number;
  scanned_at: string;
}

export interface Paged<T> {
  rows: T[];
  total: number;
}

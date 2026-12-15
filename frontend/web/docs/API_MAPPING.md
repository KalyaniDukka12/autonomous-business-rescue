# RESCUE AI – React Frontend: API-to-Frontend Mapping (Phase 1)

Status: **inspection complete, no code changed.** Backend tests at baseline: `127 passed, 1 skipped`.

Every response shape below was **captured from the real FastAPI app**, not taken from documentation. The capture ran all
five scenarios end to end (trigger, run, reject, approve, duplicate approve, edit draft, reset) against a temporary
SQLite database with `LLM_PROVIDER=deterministic`. The project databases were not touched.

---

## 1. Connection facts

| Item | Value |
|---|---|
| Base path | `/api/v1` (OpenAPI at `/openapi.json`, Swagger at `/docs`) |
| Default backend URL | `http://localhost:8000` → `VITE_API_BASE_URL=http://localhost:8000/api/v1` |
| CORS | Already allows `http://localhost:5173` (Vite default), `:3000`, `:8501`. **No backend change needed.** Exposes `X-Total-Count`, `X-Request-ID` |
| Error shape (all errors) | `{ detail: string, code: string, details: object, request_id: string }` |
| Error codes seen | `not_found` (404), `conflict` (409), `workflow_unavailable` (409), `validation_failed` (422), `validation_error` (422, with `details.errors[{field,message}]`), `invalid_value` (422), `insufficient_stock` (409), `execution_not_allowed` (409), `internal_error` (500) |
| Pagination | `limit` (1–500, default 100), `offset`; total in `X-Total-Count` header. Applies to `/incidents`, `/approvals`, `/knowledge/history`, `/audit-logs`, `/data/{table}` |
| Auth | None. There is no user or role model |
| Long calls | `POST /incidents/{id}/run` and approve/reject run agents **synchronously** inside the request. With Ollama active these can take tens of seconds. The Streamlit client uses a 120 s timeout. **Plan:** 15 s for reads, 120 s for workflow mutations |
| Timestamps | **Mixed formats.** Some include an offset (`2026-12-14T06:44:48.742209+00:00`); many DB columns are naive (`2026-12-14T06:44:48.343114`). All are UTC. The frontend must parse naive values as UTC |

---

## 2. Endpoint inventory (complete – 26 operations from `/openapi.json`)

| # | Method & path | Purpose | Used by page(s) |
|---|---|---|---|
| 1 | `GET /health` | API/DB/checkpointer/LLM status | Header connection badge |
| 2 | `GET /dashboard/summary` | KPIs, supplier reliability, last 20 audit rows | Dashboard |
| 3 | `GET /incidents` `?severity&status&supplier_id&type&limit&offset` | Incident rows (enriched) | Dashboard, Incidents, pickers |
| 4 | `POST /incidents/scan` | Run monitoring over detected incidents | Scenario launcher |
| 5 | `GET /incidents/{id}` | Full detail incl. all agent outputs + `workflow` | Investigation, Decision, Approval, Comms, Learning, Workflow viz |
| 6 | `POST /incidents/{id}/run` `?restart=bool` | Start workflow up to approval gate (or return existing) | Incident detail, Scenario launcher |
| 7 | `GET /incidents/{id}/workflow` | Checkpoint state, timeline, approval history | Workflow viz, Approval |
| 8 | `GET /incidents/{id}/cross-links` | Group membership + rationale | Incidents, Investigation |
| 9 | `GET /incidents/{id}/execution` | Execution runs + transfers/reservations/POs | Execution |
| 10 | `PUT /incidents/{id}/communications/{audience}` | Edit draft / mark reviewed | Communication |
| 11 | `POST /simulation/what-if` | Single deterministic cost comparison | What-if |
| 12 | `GET /approvals` `?status&incident_id` | Approval requests | Approval, Dashboard |
| 13 | `GET /approvals/{id}` | One approval | Approval |
| 14 | `POST /approvals/{id}/decide` | Generic decision (alternative) | — (not needed) |
| 15 | `POST /approvals/{id}/approve` | Approve + resume LangGraph thread | Approval |
| 16 | `POST /approvals/{id}/reject` | Reject (reason ≥ 3 chars) + resume | Approval |
| 17 | `GET /knowledge/history` `?supplier_id` | Historical incidents | Learning |
| 18 | `GET /knowledge/insights` | Supplier patterns, anomalies, recommendations | Learning, Dashboard |
| 19 | `GET /settings/decision-weights` | Current scoring weights | Decision (display) |
| 20 | `PUT /settings/decision-weights` | Change weights | Optional settings panel |
| 21 | `GET /audit-logs` `?incident_id&order=asc\|desc` | Audit trail | Audit, Dashboard |
| 22 | `GET /suppliers/anomalies` | Z-score anomaly per supplier | Dashboard, Learning |
| 23 | `GET /data/validate` | Data integrity checks | Scenario launcher (post-reset) |
| 24 | `GET /data/{table}` | Raw table rows (19 tables) | Lookups: products, suppliers, warehouses, inventory, customer_orders, purchase_orders, supplier_performance |
| 25 | `POST /data/reset` | Purge checkpoints + reseed | Scenario launcher (confirmed) |
| 26 | `POST /data/trigger-scenario/{SCENARIO_n}` | Inject a scenario (idempotent: returns existing incidents if already triggered) | Scenario launcher |

---

## 3. Verified response shapes (fields the UI will rely on)

### 3.1 `GET /incidents` row (also the base of `GET /incidents/{id}`)
`id, scenario_id, order_id, supplier_id, product_id, purchase_order_id, group_id, root_cause_id, title, status, severity,
priority_score, created_at, resolved_at, workflow_thread_id, detection_evidence, investigation, decision, execution,
communications, learning, escalation_required` **plus enriched fields** `customer_name, sla_penalty_per_day, due_date,
product_name, supplier_name, shortage_quantity` (null until monitoring or investigation has run).

Incident status lifecycle (from agent code): `DETECTED → INVESTIGATED → AWAITING_APPROVAL | ESCALATED → EXECUTED`.
The workflow-level status (`/workflow`) additionally reports `NOT_STARTED, MONITORED, EXECUTION_FAILED, COMPLETE`.

### 3.2 `GET /incidents/{id}` extra fields
- `group`: IncidentGroup row or null (`id, lead_incident_id, member_incident_ids, rationale, …`)
- `orders[]`: `{incident_id, order_id, customer_name, due_date, sla_penalty_per_day, quantity, fulfilled_quantity}`
- `workflow`: same object as `GET /incidents/{id}/workflow` (§3.6)
- `detection_evidence`: `{shortage_quantity, local_gap, requirement, threshold_rule{rule, limit_days, purchase_order_id,
  observed_delay_days, breached}, supplier_anomaly{…§3.10}, priority_components{customer_impact, financial_impact,
  time_sensitivity, operational_impact (0–25 each)}, scanned_at}`

### 3.3 `incident.investigation`
`confirmed_facts[], inferred_conclusions[], missing_information[], unverified_assumptions[],
evidence[{source_type, record_id, finding}], confidence (0–1), shortage_quantity,
shortage_assessment{product_id, destination, requirement, local_available, local_gap, transferable, network_available,
shortage, transfer_legs[{source, destination, quantity, unit_cost, lead_days, cost}]},
inventory_snapshot{product_id, stocks{WH-xxx: {on_hand, reserved, available}}},
root_cause_narrative{summary, contributing_factors[], unknowns[]}, narrative_source`

### 3.4 `incident.decision`
`options[], recommended_option, approval_id, escalation_required, escalation_reason, weights{5 criteria},
weights_source, winning_reasons[], expedite_vs_penalty | null, cost_warning | null,
strategies_not_generated[{strategy, reason}], excluded_options[{option_id, reason}], shortage_assessment,
inventory_snapshot, group_id, member_incident_ids[], tradeoff_narrative{summary, option_notes{id: text},
recommendation_rationale}, narrative_source, evaluated_at`

**Option** (`options[i]`, identical to `approval.option_snapshot`):
`option_id, strategy, title, description, feasible, cost, delivery_days, late_days, on_time_fraction, reliability,
risk_points, supplier_id, transfer_quantity, transfer_warehouse_id, rescue_quantity,
cost_breakdown{procurement, transfer, sla_penalty, total},
plan{transfers[], procurement{supplier_id, supplier_name, quantity, unit_price, premium_pct, lead_days, total_cost} | null,
wait_purchase_order_id, partial_shipment, on_time_quantity, late_quantity, reservation_preview{order_id: qty}},
scores{cost_efficiency, delivery_feasibility, supplier_reliability, customer_impact, operational_risk},
weighted_contributions{same keys}, total_score`

`expedite_vs_penalty`: `expedite_option_id, expedite_total_cost, wait_option_id, wait_total_cost, sla_penalty_per_day,
late_days_if_waiting, cost_difference, breakeven_delay_days, cheaper_option_id, verdict`

Strategy ids seen: `HYBRID_TRANSFER_SUPPLIER_SUP-xxx`, `SUPPLIER_SUP-xxx`, `INTER_WAREHOUSE_TRANSFER`, `WAIT_PRIMARY`
(code also produces `FULFIL_FROM_STOCK`, `SPLIT_SHIPMENT_SUP-xxx`). The UI renders whatever `options[]` contains and
assumes nothing about which options exist.

### 3.5 Approval row (`GET /approvals`, `/approvals/{id}`)
`id, incident_id (plan owner), status (PENDING|APPROVED|REJECTED|SUPERSEDED), selected_option, option_snapshot{Option},
workflow_thread_id, reviewer_notes, rejection_count, created_at, decided_at`

### 3.6 Workflow status (`GET /incidents/{id}/workflow`)
`incident_id, plan_owner_incident_id, group_id, thread_id ("rescue-INC-xxxx"), exists, paused_for_approval,
next_nodes[] (["human_approval_gate"] while paused), status, pending_approval_id, rejection_count,
timeline[{agent, status, at}], approval_history[{approval_id, option, status, reviewer_notes, created_at, decided_at}]`

Timeline agents emitted by LangGraph nodes: `monitoring, cross_incident, investigation, decision, human_approval_gate,
execution, escalation, communication, learning`. Statuses: `complete | escalated | approved | rejected | failed`.

### 3.7 Approve / reject response
`{approval_id, decision, incident_id, status, next_approval_id, execution | null, communications | null, learning | null}`
- Approve → `status: "COMPLETE"`, execution/communications/learning populated.
- First reject → `status: "AWAITING_APPROVAL"`, `next_approval_id` = the new re-scored approval.
- Second reject → workflow escalates.
- Repeat decision → **409** `"Approval … was already decided (APPROVED)"`.
- Stale checkpoint → **409** `code: workflow_unavailable` → UI offers "Restart workflow" (`run?restart=true`).

### 3.8 Execution (`GET /incidents/{id}/execution`)
`{incident_id, runs[{id, approval_id, incident_id, option_id, status, steps[{step: transfer|purchase_order|reserve, …}],
error, started_at, finished_at, transfers[{product_id, source_warehouse_id, destination_warehouse_id, quantity, cost,
status}], reservations[{order_id, product_id, warehouse_id, quantity, status}], purchase_orders[{id, supplier_id,
product_id, quantity, order_date, expected_delivery_date, status: "SIMULATED", purpose: "RESCUE", unit_price}]}]}`

`estimated_cost`, `actual_cost` and `simulated: true` exist only on **`incident.execution`** (the report blob), not in
`runs[]`. The Execution page reads both.

### 3.9 Communications (`incident.communications[]`)
`{audience: customer|supplier|warehouse_operations|executive_leadership, subject, body, message, source, status
(DRAFT|EDITED|REVIEWED), edited, sent:false, generated_at, updated_at?}`. Edit with
`PUT …/communications/{audience}` body `{subject, body, reviewed}`. The edit is applied to every incident in the group.

### 3.10 Learning & insights
- `incident.learning`: `history_id, similar_incidents[{history_id, similarity, supplier_id, product_id, summary, strategy,
  estimated_cost, actual_cost, resolution, outcome{delay_days,on_time}, resolution_hours}], patterns{…}, recommendations[],
  recommendation_source, recorded{strategy, estimated_cost, actual_cost, resolution_hours, supplier_outcome{…}},
  rules_modified:false`
- `/knowledge/history` row: `id, incident_id, supplier_id, product_id, summary, resolution, selected_strategy,
  estimated_cost, actual_cost, resolution_hours, supplier_outcome, resolved_at`
- `/knowledge/insights`: `supplier_patterns[{supplier_id, name, reliability, incident_count, average_delay_days,
  average_cost_variance}], supplier_anomalies[…], recommendations[], rules_modified_automatically`
- Anomaly: `supplier_id, samples, latest_delay_rate, baseline_mean, baseline_std, z_score, delta, method
  (zscore|insufficient_data), is_anomaly, severity, reason`

### 3.11 Dashboard summary
`total_incidents, open_incidents, active_count, pending_approvals, resolved_count, escalated_count, critical_count,
high_priority_count, total_financial_exposure (SLA $/day over open incidents), average_rescue_priority_score,
supplier_reliability[{supplier_id, name, score}], recent_agent_timeline[20 audit rows]`

### 3.12 Audit log row
`{id, incident_id, agent, action, details{…}, created_at}`. Agent/action pairs seen: `data/SCENARIO_TRIGGERED,
monitoring/INCIDENT_SCAN, cross_incident/INCIDENTS_GROUPED, investigation/EVIDENCE_BUILT, decision/OPTIONS_SCORED,
human_approval/APPROVAL_DECIDED, execution/ACTION_EXECUTED, communication/DRAFTS_CREATED, learning/LESSONS_RECORDED,
orchestrator/INCIDENT_ESCALATED|WORKFLOW_RESTARTED, human_review/DRAFT_EDITED|WEIGHTS_UPDATED`.

### 3.13 What-if (`POST /simulation/what-if`)
Request: `product_id*, shortage_quantity*, supplier_id?, warehouse_transfer_quantity, delay_days, split_quantity,
sla_penalty_per_day`.
Response: `product_id, shortage_quantity, supplier_id, supplier_lead_days, supplier_capacity_sufficient,
supplier_quantity, transfer_quantity, supplier_cost, transfer_cost, total_rescue_cost, sla_penalty_exposure,
split_quantity, expedite_beats_penalty`. Errors: 404 unknown product/supplier, 422 `SUP-x does not supply PROD-y`.

---

## 4. Page-by-page mapping

| Page | Endpoints | Notes |
|---|---|---|
| **1 Executive Dashboard** | `/dashboard/summary`, `/incidents?limit=500`, `/approvals?status=PENDING`, `/suppliers/anomalies`, `/knowledge/insights` | KPI cards map 1:1 to summary fields. Priority and status distribution charts are **counts** of the incident list (display grouping, not business logic). Exposure chart: `sla_penalty_per_day` per open incident. Trend chart: `created_at` per day, plus `/knowledge/history.resolved_at`, **shown only when the data spans more than one day**. Seeded incidents share one timestamp, so the chart is otherwise hidden instead of faked |
| **2 Incident Management** | `/incidents` (+ `status`, `severity`, `supplier_id` server filters) | Search, sort and pagination run client-side over a single `limit=500` fetch (demo volume: 7 incidents). Server-side filters are used where they exist. `group_id` badge, with `/cross-links` on hover/detail |
| **3 Investigation** | `/incidents/{id}`, `/incidents/{id}/cross-links`, `/data/purchase_orders`, `/data/suppliers`, `/data/warehouses` | Facts, inferences and unknowns map to `confirmed_facts`, `inferred_conclusions`, and `missing_information + unverified_assumptions`. Warehouse stock comes from `investigation.inventory_snapshot`. PO details are looked up via `/data/purchase_orders`. The timeline uses `workflow.timeline` up to `decision`. "Run workflow" button → `POST /run` |
| **4 Decision Center** | `/incidents/{id}` → `decision` | Every field required by the spec exists (§3.4). The narrative (`tradeoff_narrative`, `narrative_source`) is rendered in a separate panel from the numeric scores. Shows `cost_warning`, `expedite_vs_penalty.verdict`, `strategies_not_generated`, `excluded_options`, `escalation_reason`. Weights come from `decision.weights` |
| **5 Human Approval** | `/approvals?status=PENDING`, `/approvals?incident_id=…`, `/incidents/{owner}` (alternatives = other `decision.options`), `/incidents/{id}/workflow` (history), `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject` | These are the real endpoints: they record the decision in the DB and call `graph.invoke(None)` on thread `rescue-<owner>`. Buttons are disabled while a mutation is in flight; 409 is shown as "already decided" or "workflow unavailable" with a restart action. On success: invalidate incidents, approvals, workflow, summary, audit and execution |
| **6 Execution** | `/incidents/{id}/execution`, `/incidents/{id}` → `execution` | Labelled "SIMULATED" everywhere (backend PO status is literally `SIMULATED`). Estimated vs actual come from `incident.execution`. Shows `runs[].error` and status `FAILED` |
| **7 Communication** | `/incidents/{id}` → `communications`, `PUT …/communications/{audience}` | Edit, "Mark reviewed" and copy to clipboard. No sending. Financial scoping is enforced in the backend (customer and supplier drafts are generated from audience-scoped facts). The frontend renders each draft as returned and **never injects** cost or decision data into a draft view |
| **8 Learning** | `/knowledge/history`, `/knowledge/insights`, `/incidents/{id}` → `learning` | Two visually distinct zones. "Historical record" holds history rows, `similar_incidents`, `recorded` and patterns. "Recommendations" holds `recommendations[]` with their `recommendation_source` |
| **9 Audit Trail** | `/audit-logs?incident_id&order&limit=500` | Only `incident_id` is filtered server-side. Agent, action and date filters run client-side over the fetched page (see Gap G2) |
| **10 What-if** | `/simulation/what-if`, `/data/products`, `/data/suppliers`, `/data/supplier_products` | Inputs are exactly the request fields. Dropdowns come from the data tables. **See Gap G1**: the API returns one cost comparison, not a ranked set of strategies |
| **Workflow viz** | `/incidents/{id}/workflow` (+ incident blobs for output summaries) | §5 |
| **Scenario launcher** | `/data/trigger-scenario/{id}`, `/incidents/scan`, `/incidents/{id}/run`, `/data/reset`, `/data/validate` | §6 |
| **Header** | `/health` (poll 30 s), `/approvals?status=PENDING` (bell count) | LLM provider badge from `health.llm.active_provider` |

---

## 5. Agent workflow visualisation – data source

The 7 displayed stages map onto real LangGraph timeline entries:

| UI stage | Timeline `agent` | Output summary taken from |
|---|---|---|
| Monitoring | `monitoring` (+ `cross_incident` shown as sub-step) | `detection_evidence` (priority, threshold rule, anomaly), `group` |
| Investigation | `investigation` | `investigation.shortage_quantity`, `confidence` |
| Decision | `decision` (status `escalated` = no feasible option) | `decision.recommended_option`, option count |
| Human Approval | `human_approval_gate` | `workflow.paused_for_approval`, `approval_history` |
| Execution | `execution` / `escalation` | `incident.execution` (status, PO id, cost) |
| Communication | `communication` | draft count/status |
| Learning | `learning` | `learning.similar_incidents.length`, recommendations |

- **Paused state:** `paused_for_approval: true` and `next_nodes: ["human_approval_gate"]`. The approval node is drawn as
  an active pause, and every later stage as "Not started – waiting for human decision".
- **Rejection loop:** the timeline contains repeated `decision` and `human_approval_gate` entries. The UI shows each
  attempt in turn rather than collapsing them.
- **Escalation path (Scenario 5):** `decision: escalated` → `escalation` → `communication` → `learning`, with no approval
  stage. The approval stage is rendered as "Skipped – escalated".
- **Timestamps:** only one timestamp per stage (`at`, the completion time). No start time exists (Gap G3).

---

## 6. Demo scenarios

There is no "list scenarios" endpoint. The five ids (`SCENARIO_1`…`SCENARIO_5`) and their labels are already hardcoded
as display copy in `streamlit_app.py`. React will do the same: ids, title and one-line description only. All scenario
logic stays in `seed_data.py`. Triggering is idempotent; the response lists the created incident ids.

| Id | Label | Lead incident | Expected path (verified) |
|---|---|---|---|
| SCENARIO_1 | VIP laptop order – hybrid rescue | INC-1001 | Approve → `HYBRID_TRANSFER_SUPPLIER_SUP-003`, $232,200, PO-RESCUE-INC-1001 |
| SCENARIO_2 | Cross-incident cascade | INC-1002 (+1003, 1004 in GRP-01) | One approval for the group, alt supplier SUP-002 |
| SCENARIO_3 | Expedite vs SLA penalty | INC-1043 | `cost_warning` + `expedite_vs_penalty` proof; reject loop demo |
| SCENARIO_4 | Warehouse rebalancing | INC-1044 | `INTER_WAREHOUSE_TRANSFER` only, $1,440, no PO |
| SCENARIO_5 | Global stockout – escalation | INC-1045 | Escalated at decision, no approval, SLA-credit drafts |

Grouped incidents: approvals and the workflow thread belong to the **plan owner** (`plan_owner_incident_id`). Opening
INC-1003 must show the approval of INC-1002. The `/workflow` endpoint already resolves this.

---

## 7. Gaps found (backend capability vs requested UI)

No backend change will be made without approval. Each gap has a frontend-only fallback.

| # | Gap | Frontend-only fallback (default plan) | Optional backend change (needs approval) |
|---|---|---|---|
| **G1** | **What-if returns a single cost comparison**, not "available strategies, feasibility, delay, recommended strategy". The full option generator runs only inside the workflow | Present the response honestly: rescue cost breakdown, SLA exposure, capacity check and `expedite_beats_penalty` as the verdict. Let the user add up to 3 input sets side by side (each a separate API call) to compare suppliers. No client-side scoring | New read-only endpoint that runs the existing `decision_engine` option generator for arbitrary inputs |
| G2 | `/audit-logs` filters only by `incident_id`; there are no agent, action or date filters | Client-side filtering over `limit=500` (the demo produces about 40–80 rows) | Add `agent`, `action`, `since`, `until` query params |
| G3 | Workflow timeline has completion time only (`at`), no start time or per-stage duration | Show the completion time. Derive "time since previous stage" from consecutive entries and label it as such | Record start time in `mark()` (touches workflow logic; not recommended) |
| G4 | No authentication or roles | Static "Demo Operator" profile chip. Audience scoping of drafts relies on the backend's existing fact filtering | Out of scope |
| G5 | No notifications endpoint | Bell shows the count of pending approvals | — |
| G6 | No scenario metadata endpoint | Display copy for the 5 ids, same as Streamlit | Small `GET /data/scenarios` |
| G7 | Incident list has no search or sort params | Client-side, fine at demo scale | Add `q`, `sort` |
| G8 | No historical incident trend data (seeded incidents share one `created_at`) | Hide the trend chart when there is less than one day of spread; show history-based resolution trend instead | — |

---

## 8. Frontend structure (to be created in Phase 2)

```
frontend/
  streamlit_app.py, api_client.py      ← untouched
  web/
    docs/API_MAPPING.md                ← this file
    src/
      services/  apiClient.ts (axios, base URL, timeouts, error normaliser), endpoints.ts (one function per route)
      types/     api.ts (interfaces from §3)
      hooks/     useIncidents, useIncident, useWorkflow, useApprovals, useDecide, … (TanStack Query, query keys + invalidation)
      layouts/   AppLayout (collapsible navy sidebar + header)
      components/ ui/ (shadcn), KpiCard, DataTable, StatusBadge, WorkflowTimeline, EvidenceCard, OptionCard, ApprovalCard, EmptyState, ErrorState, Skeletons, ErrorBoundary
      pages/     Dashboard, Incidents, IncidentInvestigation, DecisionCenter, ApprovalCenter, ExecutionCenter, CommunicationCenter, Learning, AuditTrail, WhatIf, ScenarioLauncher
      utils/     format.ts (money, dates incl. naive-UTC parsing, labels)
```

Query invalidation after mutations:
- `run`, `approve`, `reject` → `incidents`, `incident(id)`, `workflow(id)`, `approvals`, `summary`, `audit`, `execution(id)`, `history`, `insights`
- `trigger`, `scan`, `reset` → everything
- `editDraft` → `incident(id)`, `audit`

---

## 9. Decisions requested before Phase 2

1. **G1 What-if:** accept the frontend-only presentation of the existing single comparison (default), or approve a
   new read-only backend endpoint?
2. **G2/G6/G7:** keep client-side filtering and hardcoded scenario labels (default), or approve small additive query
   params or endpoints?
3. Confirm the location `frontend/web/` and Vite dev port 5173 (already allowed by backend CORS).

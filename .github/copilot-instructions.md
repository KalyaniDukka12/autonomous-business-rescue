# GITHUB COPILOT AGENT MASTER SPECIFICATION
## Project: Autonomous Business Rescue Agent (Client-Ready Local Backend & Multi-Agent Runtime)
 
---
 
### 1. CORE DIRECTIVE FOR GITHUB COPILOT
You are acting as a Principal Agentic AI Architect and Python Backend Engineer. Your task is to build the **backend multi-agent runtime** for the **Autonomous Business Rescue Agent**.
 
**CRITICAL ARCHITECTURAL MANDATE — BUILD AN AGENT, NOT A CRUD PROJECT:**
- **DO NOT** build a standard CRUD REST wrapper, a single-prompt LLM wrapper, or a basic RAG chatbot.
- **DO** build a genuine, event-driven, stateful **Multi-Agent System** powered by **LangGraph** where 6 specialized autonomous agents collaborate via strongly typed state objects, invoke deterministic Python/SQL tools, maintain an immutable audit trail, detect cross-incident dependencies, run deterministic What-If simulations, and pause cleanly at a **Human-in-the-Loop (HITL) Governance Gate** before executing state-mutating actions.
- **LOCAL-FIRST & CLIENT-DEMO READY:** The entire backend must run **100% locally** with zero cloud dependencies, zero paid ERP integrations, and zero external API failures. Configure **Ollama** (`llama3.2` / `qwen2.5`) as the primary local LLM provider, paired with an automatic **Deterministic Cognitive Fallback Engine** so live client/hackathon demos never fail if the LLM service is offline or slow.
 
---
 
### 2. ENTERPRISE REAL-TIME SYNTHETIC DATA PHILOSOPHY
The synthetic data layer must **not** look like random toy records (`"Test Product 1"`, `"Customer A"`). It must mirror **real-time operational ERP/WMS/OMS telemetry** in an enterprise retail & supply-chain company (e.g., SAP S/4HANA + Manhattan WMS + Salesforce OMS style schemas):
- **Realistic Identifiers & Naming:** Realistic SKUs (`SKU-ENT-LTP-X1`), lot/batch codes, carrier tracking formats (`1Z999AA10123456784`), real B2B enterprise accounts (`GlobalFin Bank Corp`, `CloudScale Data Centers`, `Apex Health Network`), realistic regional distribution hubs (`WH-001: Chicago Central Hub`, `WH-002: Newark East Coast FC`), and SLA penalty clauses (`$4,500/day` late-delivery penalties).
- **Temporal Realism:** All timestamps (`order_date`, `expected_delivery_date`, `last_updated`, `detection_timestamp`) must be dynamically anchored relative to `datetime.now(timezone.utc)` at seed/reset time so that during any live client demo, "due tomorrow", "delayed by 3 days", and "in-transit" statuses are genuinely real-time.
- **Relational Integrity & Cascading Realism:** Every record must link cleanly across 11 normalized SQLite tables (`products`, `suppliers`, `warehouses`, `inventory`, `customer_orders`, `order_items`, `purchase_orders`, `supplier_performance`, `deliveries`, `incident_history`, `business_rules`) plus 3 agent governance tables (`incidents`, `approval_requests`, `audit_logs`).
- **Pre-Wired Live Disruption Scenarios (One-Click Triggerable):**
  1. `SCENARIO_1` (**Primary Flagship Demo**): VIP Order `ORD-1024` requires `500` units of `PROD-101` (ProBook X1 Enterprise Laptop) due in 24 hours. `WH-001` has `300` units; `WH-002` has `100` units. Primary vendor `SUP-001` delayed `PO-001` (200 units) by 3 days due to port customs hold. Domestic backup `SUP-002` (+15% cost, 2-day lead) and `SUP-003` (+28% cost, 1-day expedite) are available.
  2. `SCENARIO_2` (**Cross-Incident Cascade**): `SUP-001` delays `PO-002` (200 units of `PROD-102` 4K Monitors), simultaneously starving three separate customer orders (`ORD-1025`, `ORD-1028`, `ORD-1031`). Agents must group `INC-1002`, `INC-1003`, and `INC-1004` into `GRP-01` and generate **one consolidated rescue plan** rather than three duplicate POs.
  3. `SCENARIO_3` (**High-Cost Expedite vs. SLA Penalty Trade-off**): `ORD-1035` needs `70` units of `PROD-108` (Server Cabinets); `WH-001` has `20`, all other hubs have `0`. Alternative supplier `SUP-004` charges a 45% expedite premium—Decision Agent must prove mathematically whether expediting beats paying the `$3,500/day` SLA penalty.
  4. `SCENARIO_4` (**Pure Inter-Warehouse Rebalancing**): `ORD-1040` needs `120` units of `PROD-112` (Barcode Scanners); `WH-001` has `40`, while `WH-003` holds `150` surplus units—resolvable purely via internal freight transfer at a fraction of procurement cost.
  5. `SCENARIO_5` (**Unresolvable Global Stockout & Executive Escalation**): `ORD-1045` needs `40` units of `PROD-115` (AI Tensor Accelerators); `WH-001` has `5`, all other hubs and suppliers have `0` immediate capacity. System must detect infeasibility, trigger `ESCALATED` status, and draft executive/customer SLA credit communications.
 
---
 
### 3. STRICT ARCHITECTURAL RULES (LLM vs. DETERMINISTIC PYTHON)
Never allow an LLM to perform math, invent prices, fabricate supplier IDs, or mutate database state directly:
1. **Deterministic Python Engines Handle All Math & Rules:**
   - Shortage quantities, stock allocation, transfer costs, expedited PO premiums, SLA penalty exposure, Rescue Priority Scores (0–100), weighted multi-criteria decision scores, and What-If simulations MUST be computed in pure Python functions using exact database records.
2. **LLM Handles Cognitive Synthesis & Communication:**
   - The LLM receives verified JSON tool outputs from Python/SQL and generates: root-cause narrative synthesis, trade-off explanations comparing Option A/B/C/D, context-aware customer/supplier/warehouse messages, and lessons-learned summaries.
3. **Zero Hallucination & Evidence Traceability:**
   - Every finding produced by the Investigation Agent must cite exact synthetic record IDs (`PO-001`, `WH-002`, `ORD-1024`, `SUP-001`) and explicitly separate `confirmed_facts`, `inferred_conclusions`, `missing_information`, and `unverified_assumptions`.
4. **Idempotency & Governance:**
   - Approving an action twice must never create duplicate POs or double-deduct warehouse inventory. Rejected actions must loop back to the Decision Agent for re-evaluation or escalate after 2 rejections.
 
---
 
### 4. EXACT REPOSITORY STRUCTURE TO GENERATE
Build the backend cleanly inside `autonomous-business-rescue/backend/`:
 
```text
autonomous-business-rescue/
├── .env.example
├── README.md
├── synthetic_data/                  # Auto-exported CSV/JSON mirrors of live SQLite state
└── backend/
    ├── requirements.txt
    ├── app/
    │   ├── main.py                  # FastAPI entrypoint, CORS, lifespan auto-seed
    │   ├── config.py                # Pydantic Settings (Ollama + Deterministic fallback)
    │   ├── database.py              # SQLite engine with PRAGMA foreign_keys=ON
    │   ├── models/
    │   │   └── domain_models.py     # All 14 SQLAlchemy ORM models
    │   ├── schemas/
    │   │   └── contracts.py         # Strict Pydantic v2 schemas for every agent I/O
    │   ├── services/
    │   │   └── llm_service.py       # Local Ollama client + structured JSON + fallback
    │   ├── simulation/
    │   │   ├── impact_calculator.py # Rescue Priority Score (0-100) & SLA financial math
    │   │   ├── cross_incident.py    # Shared root-cause grouping & deduplication engine
    │   │   └── what_if_engine.py    # Interactive deterministic scenario simulator
    │   ├── agents/
    │   │   ├── tools.py             # Read-only SQL inspection & simulated write tools
    │   │   ├── monitoring_agent.py  # Rule-based + statistical anomaly watchdog
    │   │   ├── investigation_agent.py # Multi-table SQL detective + evidence builder
    │   │   ├── decision_agent.py    # Multi-option generator + weighted scoring model
    │   │   ├── execution_agent.py   # HITL-gated simulated PO/transfer executor + rollback
    │   │   ├── communication_agent.py # Stakeholder message drafter (Customer/Supplier/WH)
    │   │   └── learning_agent.py    # Historical pattern analyzer (TF-IDF + SQL)
    │   ├── orchestration/
    │   │   ├── state.py             # LangGraph TypedDict shared state contract
    │   │   └── workflow.py          # Stateful LangGraph graph + MemorySaver HITL interrupt
    │   ├── data/
    │   │   ├── seed_data.py         # Deterministic Faker generator + 5 demo scenarios
    │   │   └── validation.py        # Referential integrity & stock invariant verifier
    │   └── api/
    │       └── routes.py            # Complete REST API for all 8 dashboard views
    └── tests/
        ├── test_data_integrity.py
        ├── test_agents_and_math.py
        └── test_end_to_end_workflow.py

5. DETAILED AGENT & ORCHESTRATOR SPECIFICATIONS
A. LangGraph Orchestrator (app/orchestration/workflow.py)
Define RescueWorkflowState(TypedDict) containing incident_id, incident_data, cross_incident_group, investigation_report, decision_report, approval_id, approval_status, rejection_notes, rejection_count, execution_report, communications, learning_report, agent_timeline, and status.
Compile the StateGraph with MemorySaver() and interrupt_before=["human_approval_gate"] so execution pauses after decision_node and resumes cleanly when POST /api/v1/approvals/{approval_id}/decide is called.
Graph Topology:START $\rightarrow$ monitoring_node $\rightarrow$ (if incident) cross_incident_node $\rightarrow$ investigation_node $\rightarrow$ decision_node $\rightarrow$ [INTERRUPT: human_approval_gate]
On APPROVED $\rightarrow$ execution_node $\rightarrow$ communication_node $\rightarrow$ learning_node $\rightarrow$ END
On REJECTED (if rejection_count < 2) $\rightarrow$ decision_node (re-evaluates excluding rejected option)
On REJECTED (if rejection_count >= 2 or escalation_required == True) $\rightarrow$ escalation_node $\rightarrow$ communication_node $\rightarrow$ END
B. The Six Specialized Agents (app/agents/)
Monitoring Agent (monitoring_agent.py): Scans customer_orders, inventory, purchase_orders, and supplier_performance using deterministic threshold rules (shortage > 0, supplier delay > max_acceptable_delay_days) + z-score/rate anomaly checks on supplier delay rates. Emits structured MonitoringOutput and computes the Business Rescue Priority Score (0–100) (Customer Impact 0-25 + Financial Impact 0-25 + Time Sensitivity 0-25 + Operational Impact 0-25).
Investigation Agent (investigation_agent.py): Queries orders, order items, multi-warehouse stock, open/delayed POs, and supplier delay history. Outputs InvestigationOutput with explicit evidence records (source_type, record_id, finding), calibrated confidence score based on data completeness, and separated facts vs. inferences.
Decision Agent (decision_agent.py): Builds 3 to 4 concrete alternatives (OPTION_A: Hybrid Inter-Warehouse Transfer + Backup Supplier; OPTION_B: Full Expedited Backup Supplier; OPTION_C: Wait for Primary Supplier + Absorb SLA Penalty; OPTION_D: Split Shipment Partial Fulfilment). Scores each deterministically across configurable weights (Cost Efficiency 25%, Delivery Feasibility 25%, Supplier Reliability 15%, Customer Impact 20%, Operational Risk 15%) and creates a PENDING ApprovalRequest.
Execution Agent (execution_agent.py): Verifies ApprovalRequest.status == "APPROVED" and checks idempotency. Executes simulated actions inside a database transaction: creates simulated expedited PurchaseOrder records (PO-RESCUE-XXX), executes inter-warehouse Inventory transfers (WH-002 $\rightarrow$ WH-001), reserves stock for the affected order, updates Incident.status = "EXECUTED", and supports simulated failure rollback.
Communication Agent (communication_agent.py): Drafts tailored, context-grounded communications for the Customer (SLA update), Backup/Primary Supplier (expedite/delay notice), Warehouse Operations (transfer picking manifest), and Executive Leadership (incident summary). Stores all drafts in Incident.communications.
Learning Agent (learning_agent.py): Uses TF-IDF cosine similarity + SQL filtering over incident_history to surface similar past disruptions, detects recurring supplier failure patterns (e.g., SUP-001 repeated delays), writes the resolved incident into incident_history, and generates preventive safety-stock / vendor-allocation recommendations without mutating business rules automatically.
6. FASTAPI ENDPOINTS TO IMPLEMENT (app/api/routes.py)
Expose clean, documented JSON endpoints under /api/v1:
GET /health — System & LLM provider status (ollama vs deterministic).
GET /dashboard/summary — Active/critical/resolved counts, total financial exposure, average rescue priority score, supplier reliability summary, and recent agent timeline.
GET /incidents & GET /incidents/{incident_id} — List (with severity/status/type/supplier filters) and full incident detail (investigation, decision, execution, communications, learning).
POST /incidents/scan — Run Monitoring Agent across live synthetic tables to detect new disruptions.
POST /incidents/{incident_id}/run — Execute LangGraph orchestrator from Investigation $\rightarrow$ Decision, pausing at the Human Approval Gate.
GET /incidents/{incident_id}/cross-links — Return connected incidents sharing the same root-cause supplier/PO.
POST /simulation/what-if — Run deterministic What-If comparisons (custom alternative supplier, warehouse transfer qty, delay days, split shipment).
GET /approvals & POST /approvals/{approval_id}/decide — Inspect pending actions and submit {"decision": "APPROVED" | "REJECTED", "reviewer_notes": "..."} to resume the LangGraph workflow through Execution, Communication, and Learning.
GET /knowledge/history & GET /knowledge/insights — Historical incidents, recurring supplier issues, and preventive recommendations.
GET /audit-logs — Chronological agent execution & tool invocation audit trail.
GET /data/{table_name}, POST /data/reset, POST /data/trigger-scenario/{scenario_id}, GET /data/validate — Full synthetic data control and scenario injection.
7. STEP-BY-STEP EXECUTION ORDER FOR COPILOT
When generating code for this repository, build and verify in this exact sequence:
Step 1: Generate config.py, database.py, models/domain_models.py, and schemas/contracts.py.
Step 2: Generate data/seed_data.py and data/validation.py with all 5 real-time client scenarios and run pytest tests/test_data_integrity.py.
Step 3: Generate simulation/impact_calculator.py, simulation/cross_incident.py, and simulation/what_if_engine.py.
Step 4: Generate services/llm_service.py and all 6 agents in app/agents/.
Step 5: Generate orchestration/state.py, orchestration/workflow.py, api/routes.py, and main.py.
Step 6: Generate tests/test_end_to_end_workflow.py verifying the complete lifecycle: Scan $\rightarrow$ Investigate $\rightarrow$ Cross-Incident Group $\rightarrow$ Decide $\rightarrow$ Pause at HITL $\rightarrow$ Approve $\rightarrow$ Simulate Execution $\rightarrow$ Draft Comms $\rightarrow$ Record Learning $\rightarrow$ Verify Audit Trail.
 
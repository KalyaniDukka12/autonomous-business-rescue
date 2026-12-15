# Autonomous Business Rescue Agent

A local-first, human-supervised multi-agent system for supply-chain disruption management. When a supplier delays a
shipment, six cooperating agents **detect** the problem, **investigate** it with cited evidence, **score** recovery
options with deterministic maths, **pause for a human decision**, **simulate** the approved fix, **draft** stakeholder
messages and **learn** from the outcome. Every step is written to an audit log.

> Everything runs on your machine: FastAPI + SQLite + LangGraph + an optional local Ollama model. No cloud services,
> no ERP integration. Execution is a **simulation**: no real purchase order, shipment or e-mail is ever produced.

**The one rule:** Python does all arithmetic, scoring, validation and database changes. The LLM only words verified
facts, and its output is discarded if it contains an ID, amount, quantity or date that is not in those facts.

---

## 1. Architecture

```mermaid
flowchart LR
    UI["Streamlit dashboard<br/>(frontend/)"] -- HTTP --> API
    subgraph Backend["FastAPI backend (backend/app)"]
        API["REST API<br/>api/routes.py"] --> WS["WorkflowService<br/>orchestration/service.py"]
        WS --> G["LangGraph workflow<br/>+ SQLite checkpointer"]
        G --> A1["Monitoring"] --> A2["Cross-incident grouping"] --> A3["Investigation"] --> A4["Decision"]
        A4 -. "pause: human_approval_gate" .-> H(("Human"))
        H -. "approve / reject" .-> A5["Execution"]
        A5 --> A6["Communication"] --> A7["Learning"]
        A1 & A3 & A4 & A5 --> SV
        subgraph SV["Deterministic services (no LLM)"]
            INV["inventory_service<br/>shortage, transfers, reservations"]
            ENG["decision_engine<br/>options + weighted scoring"]
            ANO["anomaly_service<br/>z-score"]
            RUL["rules_service<br/>business rules as data"]
        end
        A3 & A4 & A6 & A7 -. "facts only" .-> NAR["narrative_service<br/>guardrail + templates"]
        NAR -. "optional" .-> LLM["Ollama (llama3.2)"]
    end
    SV --> DB[("SQLite<br/>business_rescue.db")]
    G --> CP[("SQLite<br/>workflow_checkpoints.db")]
```

| Layer | Responsibility | Location |
|---|---|---|
| API | Routing, validation, status codes, pagination, error shape | `app/api`, `app/logging_config.py`, `app/errors.py` |
| Orchestration | Graph topology, persistence, resume, duplicate-start protection | `app/orchestration` |
| Agents | One focused job each, no HTTP knowledge | `app/agents` |
| Services | Reusable business logic (inventory, scoring, anomalies, rules, LLM) | `app/services`, `app/simulation` |
| Data | Models, seed data, validation | `app/models`, `app/data` |

Nodes open their own database sessions, so the compiled graph can be checkpointed to SQLite and resumed by a different
process after a restart.

## 2. Agent responsibilities

| Agent | Does | Never does |
|---|---|---|
| **Monitoring** | Threshold rules (shortage, supplier delay vs `MAX_DELAY`) **plus** statistical supplier anomalies; computes the 0-100 Rescue Priority Score (customer, financial, time, operational: 0-25 each); groups related incidents | Use an LLM |
| **Investigation** | Builds evidence records that cite real IDs; separates **confirmed facts / inferences / missing information / unverified assumptions**; calibrates confidence from data completeness; captures the inventory snapshot used by the decision | Invent facts |
| **Decision** | Generates recovery options **only when feasible**, scores them with configurable weights, explains the winner, proves expedite-vs-penalty arithmetically, creates the PENDING approval | Let the LLM influence a number |
| **Execution** | Runs only for an APPROVED approval, inside one transaction, with idempotency keys and rollback | Execute twice, partially, or without approval |
| **Communication** | Drafts customer, supplier, warehouse and executive messages from **audience-scoped** facts; drafts are editable and never sent | Disclose internal costs to customers/suppliers |
| **Learning** | Stores outcome, strategy, estimated vs actual cost, duration, supplier result; TF-IDF similar incidents; prevention recommendations | Change business rules or weights |

## 3. End-to-end workflow

```mermaid
flowchart TD
    S([POST /incidents/ID/run]) --> M[monitoring_node]
    M --> C[cross_incident_node]
    C --> I[investigation_node]
    I --> D[decision_node]
    D -- "no feasible option" --> E[escalation_node]
    D -- "options ranked" --> G{{"human_approval_gate<br/>(interrupt, state checkpointed)"}}
    G -- "APPROVED" --> X[execution_node]
    G -- "REJECTED, fewer than 2" --> D
    G -- "REJECTED, 2 or more" --> E
    X -- "success" --> CM[communication_node]
    X -- "failure (rolled back)" --> E
    E --> CM
    CM --> L[learning_node] --> F([END])
```

* The graph really **pauses** at `human_approval_gate`. The decision is recorded in the database
  (`POST /approvals/{id}/decide`), then the *same* checkpointed thread (`rescue-<incident id>`) resumes. Earlier agents
  do not run again.
* After a restart the pending approval is still there; `POST /incidents/{id}/run` returns the existing workflow
  (`resumed_existing: true`) instead of creating a duplicate.
* A rejection re-runs the Decision Agent with the rejected option excluded and a new approval is created. A second
  rejection escalates. Approval history is kept.
* Stale or expired references (for example after the checkpoint store was cleared) return a clear `409` with
  `code: workflow_unavailable`; recover with `POST /incidents/{id}/run?restart=true`.
* Incidents sharing a supply disruption are consolidated: one workflow, one approval, one purchase order.

### How a shortage is calculated (one definition everywhere)

```
requirement      = ordered - already fulfilled                    (all orders in the group, counted once)
local_available  = on hand - reserved at the fulfilling hub
transferable     = unreserved stock other hubs can donate         (honours DONOR_RETAIN_UNITS, MAX_TRANSFER_UNITS)
shortage         = max(0, requirement - local_available - transferable)
```
Reserved stock is never counted and a unit is never counted twice. One inventory snapshot is taken at investigation
and reused by the decision; execution re-validates against live stock and fails safely if it changed.

### How options are scored

Strategies are generated only when their conditions hold: `FULFIL_FROM_STOCK`, `INTER_WAREHOUSE_TRANSFER`,
`HYBRID_TRANSFER_SUPPLIER_<supplier>`, `SUPPLIER_<supplier>` (alternative supplier), `SPLIT_SHIPMENT_<supplier>`
(only when the supplier lead time misses the due date) and `WAIT_PRIMARY` (only when an open PO covers the shortage).
Suppliers are generated from the `supplier_products` catalog, so a supplier with too little capacity yields no option.

Each option gets five 0-100 scores and a weighted total (defaults: cost 25%, feasibility 25%, supplier reliability 15%,
customer impact 20%, operational risk 15%; stored in `business_rules`, validated to sum to 100%, editable via
`PUT /settings/decision-weights`).

| Criterion | Definition |
|---|---|
| cost efficiency | min-max normalised across the options on total cost (procurement + transfer + modelled SLA penalty) |
| delivery feasibility | 100 minus `LATE_DAY_SCORE_PENALTY` per late day |
| supplier reliability | reliability of the supplier relied upon (internal stock: `INTERNAL_RELIABILITY`) |
| customer impact | share of the order delivered on time |
| operational risk | 100 minus risk points (transfer legs, external procurement, split, dependence on a delayed PO) |

Every option stores its criterion scores and weighted contributions, so the ranking is fully explainable.

## 4. Database schema

| Group | Tables |
|---|---|
| Master / transactional (11) | `products`, `suppliers`, `warehouses`, `inventory`, `customer_orders`, `order_items`, `purchase_orders`, `supplier_performance`, `deliveries`, `incident_history`, `business_rules` |
| Supplier terms | `supplier_products` (lead time, premium, capacity per supplier and product) |
| Agent governance | `incidents`, `incident_groups`, `approval_requests`, `audit_logs` |
| Execution records | `execution_runs` (unique per approval), `inventory_transfers`, `stock_reservations` |

```mermaid
erDiagram
    customer_orders ||--|{ order_items : contains
    products ||--o{ order_items : "ordered as"
    products ||--o{ inventory : "stocked as"
    warehouses ||--o{ inventory : holds
    suppliers ||--o{ purchase_orders : receives
    suppliers ||--o{ supplier_products : offers
    incident_groups ||--|{ incidents : consolidates
    customer_orders ||--o{ incidents : "affected by"
    incidents ||--o{ approval_requests : "needs"
    approval_requests ||--o| execution_runs : "executed once"
    execution_runs ||--o{ inventory_transfers : applies
    execution_runs ||--o{ stock_reservations : applies
    incidents ||--o{ audit_logs : records
```

Synthetic data is anchored to "now" at seed time (due dates, delays, supplier history) and mirrored to
`synthetic_data/*.csv|json` on reset and scenario trigger. Business rules (thresholds, weights, transfer cost, ...) live
in `business_rules`; defaults are in `app/services/rules_service.py`.

## 5. API (`/api/v1`, interactive docs at `/docs`)

Errors always look like `{"detail", "code", "details", "request_id"}`. List endpoints accept `limit` (1-500) and
`offset` and return the total in the `X-Total-Count` header.

| Method & path | Purpose |
|---|---|
| `GET /health` | API, database, workflow store, LLM provider status (`ollama` or `deterministic`) |
| `GET /dashboard/summary` | Totals, open/pending/resolved/escalated, exposure, priority, supplier reliability, recent activity |
| `GET /incidents` | List with `severity`, `status`, `supplier_id`, `type` (scenario) filters |
| `GET /incidents/{id}` | Full detail: investigation, decision, execution, communications, learning, orders, workflow |
| `POST /incidents/scan` | Run monitoring (anomalies + thresholds) over detected incidents |
| `POST /incidents/{id}/run[?restart=true]` | Run or return the workflow up to the approval gate |
| `GET /incidents/{id}/workflow` | Workflow status, thread id, next node, approval history, timeline |
| `GET /incidents/{id}/cross-links` | Group, lead incident, **why** they were grouped, related-but-not-grouped incidents |
| `GET /incidents/{id}/execution` | Execution runs with simulated POs, transfers, reservations |
| `PUT /incidents/{id}/communications/{audience}` | Edit / mark a draft reviewed (never sent) |
| `POST /simulation/what-if` | Deterministic cost comparison (catalog terms + business rules) |
| `GET /approvals`, `GET /approvals/{id}` | Pending actions and history |
| `POST /approvals/{id}/decide` `/approve` `/reject` | Resume the paused workflow. Reject requires a reason |
| `GET/PUT /settings/decision-weights` | Read or change scoring weights (must sum to 100%) |
| `GET /knowledge/history`, `/knowledge/insights`, `GET /suppliers/anomalies` | Learning and monitoring views |
| `GET /audit-logs` | Chronological audit trail (`incident_id`, `order=asc|desc`) |
| `GET /data/{table}`, `GET /data/validate`, `POST /data/reset`, `POST /data/trigger-scenario/{id}` | Synthetic data control |

## 6. Setup (Windows PowerShell)

```powershell
cd autonomous-business-rescue\backend
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000          # API + docs at http://localhost:8000/docs
```

On first start the SQLite database is created and seeded. If an older demo database with a different schema is found it
is rebuilt automatically (demo data only; there are no migrations).

Dashboard (second terminal):

```powershell
cd autonomous-business-rescue
pip install -r frontend\requirements.txt
$env:BUSINESS_RESCUE_API = "http://localhost:8000"
python -m streamlit run frontend\streamlit_app.py    # http://localhost:8501
```

### Environment variables (all optional; copy `.env.example` to `backend\.env`)

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./business_rescue.db` | Application database |
| `CHECKPOINT_DB_PATH` | `./workflow_checkpoints.db` | LangGraph checkpoint store (pending approvals survive restarts) |
| `EXPORT_MIRRORS`, `SYNTHETIC_DATA_DIR` | `true`, `../synthetic_data` | CSV/JSON mirrors on reset and trigger |
| `LLM_PROVIDER` | `ollama` | `ollama` or `deterministic` (skip the LLM entirely) |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | `http://localhost:11434`, `llama3.2` | Local model |
| `LLM_TIMEOUT_SECONDS` | `8` | Per-call timeout; a failure starts a cool-down so demos never stall |
| `LLM_COOLDOWN_SECONDS`, `LLM_MAX_TOKENS` | `60`, `450` | Skip the LLM after a failure; cap generation |
| `LOG_LEVEL` | `INFO` | Structured JSON logs; each request has an `X-Request-ID` |
| `BUSINESS_RESCUE_API` | `http://localhost:8000` | Where the dashboard finds the API |

### Ollama (optional)

```powershell
ollama pull llama3.2          # or any model you already have
ollama serve                  # usually already running as a service
$env:OLLAMA_MODEL = "llama3.2"   # must match an installed tag exactly (e.g. llama3.2:3b)
$env:LLM_TIMEOUT_SECONDS = "60"  # raise for CPU-only machines
```

`GET /health` shows whether Ollama is reachable and which provider is active. **The application works completely
without Ollama**: if the model is missing, slow, unreachable, returns malformed JSON, or its text fails the grounding
check, deterministic templates are used and the failure is logged. On a CPU-only machine a 3B model needed roughly 35-40 s
per call, so the 8 s default usually falls back to templates; raise the timeout when you want real LLM text.

## 7. Demo scenarios (values verified on a live run)

Trigger with `POST /data/trigger-scenario/SCENARIO_n`, then `POST /incidents/<id>/run`, then approve.

| # | Story | Result |
|---|---|---|
| 1 | VIP order `ORD-1024`: 500 laptops due in 24 h; stock 300 + 100; `PO-001` is 3 days late | Incident `INC-1001`, shortage **100**. Recommended `HYBRID_TRANSFER_SUPPLIER_SUP-003`: transfer 100 from WH-002 ($1,800) + buy 100 from SUP-003 ($230,400) = **$232,200**, on time. The SUP-002 hybrid is cheaper ($213,300) but a day late. Approval creates `PO-RESCUE-INC-1001`, moves 100 units, reserves 400 |
| 2 | One delayed PO starves three orders | `INC-1002/3/4` grouped as `GRP-01` (reasons recorded). One approval, one `PO-RESCUE-GRP-01` for 200 monitors from SUP-002 ($142,600); reservations follow SLA priority |
| 3 | `ORD-1035`: 70 cabinets, 20 in stock, SUP-004 +45% | `INC-1043`. Expedite costs **$105,125**; waiting costs 3 late days x $3,500 = **$10,500**. The proof states absorbing the penalty is cheaper by $94,625 and expediting only pays off beyond 30 days; the scoring still prefers the on-time option and a cost warning is shown |
| 4 | `ORD-1040`: 120 scanners, 40 local, 150 in Dallas | `INC-1044`. Pure transfer of 80 units WH-003 to WH-001 = **$1,440**, no purchase order |
| 5 | `ORD-1045`: 40 accelerators, 5 in stock, no supplier capacity | `INC-1045` is **escalated** without an approval step; customer SLA-credit and executive drafts are produced |

## 8. Testing

```powershell
cd backend
python -m pytest -q                     # whole suite
python -m pytest tests\test_execution_safety.py -q
```

Every test uses its own temporary SQLite database and checkpoint file; the LLM is never required (`LLM_PROVIDER` is
forced to `deterministic`, and LLM behaviour is tested with injected fake models).

| File | Covers |
|---|---|
| `test_inventory_service.py` | availability, reserved stock, transfer rules, shortage per scenario, reservation validation |
| `test_decision_scoring.py` | weights validation/configuration, normalisation, all strategies, expedite-vs-penalty proof, rejection exclusion |
| `test_anomaly_detection.py` | z-score, flat baseline, insufficient history, thresholds, monitoring fusion |
| `test_cross_incident_grouping.py` | multi-signal grouping, non-grouping cases, idempotency, rationale |
| `test_execution_safety.py` | success, duplicates, no approval, insufficient stock, failure mid-transaction, rollback |
| `test_workflow_persistence.py` | pause, **restart**, resume, duplicate start, rejection loop, stale references |
| `test_llm_fallback.py` | timeout, malformed JSON, cool-down, guardrail, audience-scoped facts, numbers unaffected by the LLM |
| `test_learning.py` | TF-IDF similarity and evidence, recorded outcomes, no automatic rule changes |
| `test_api.py` | validation, error shape, pagination, full HTTP lifecycle, restart, settings |
| `test_end_to_end_workflow.py` | all five scenarios, audit trail ordering |
| `test_dashboard.py` | the Streamlit app driven headlessly against a real API |

## 9. Known limitations

* **LLM quality and speed.** A small local model can word things imperfectly (a live run produced "has been executed,
  resulting in a shortage"). The grounding check blocks invented IDs, amounts, quantities and dates, not clumsy meaning;
  drafts are therefore editable, labelled with their source, and never sent. Calls run inside the request, so a slow
  model slows `run`/`approve` unless the timeout is kept low.
* **Economics vs. weights.** With the seeded SLA penalties (a few thousand dollars a day) waiting is far cheaper than
  buying on-time stock in scenarios 1-3. The fixed 25/25/15/20/15 weights still favour on-time delivery, so the report
  shows a cost warning and the arithmetic proof; the human decides. Change weights via the API if that is not the policy.
* **Modelling assumptions.** Competing demand from orders outside an incident is not modelled; groups must share product
  and fulfilling hub; partial-shipment penalties are prorated (`SPLIT_SHIPMENT_PRORATE_PENALTY`); the SLA penalty of a
  group is the sum over its orders.
* **Incident creation.** Incidents come from scenario triggers; `scan` scores and groups existing incidents rather than
  discovering new ones from raw tables.
* **Persistence.** SQLite is single-writer and single-node; there is no authentication or role model; no schema
  migrations (an outdated demo database is rebuilt). Duplicate-execution protection is a database unique key, but only
  sequential repeats are tested, not parallel requests.
* **Execution is a simulation.** It changes only this demo database.
* **Data.** Seed data is hand-written and deterministic (not Faker-generated).

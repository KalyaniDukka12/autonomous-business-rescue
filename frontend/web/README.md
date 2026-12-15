# Business Rescue AI – React frontend

Enterprise web UI for the existing FastAPI backend in `backend/`. It replaces the Streamlit dashboard (`frontend/streamlit_app.py`, kept intact) and contains **no business logic**: every figure comes from the `/api/v1` endpoints mapped in [docs/API_MAPPING.md](docs/API_MAPPING.md).

## Run

```powershell
# 1. Backend (terminal 1)
cd backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --port 8000

# 2. Frontend (terminal 2)
cd frontend\web
npm install
copy .env.example .env      # optional; defaults point to http://localhost:8000/api/v1
npm run dev                 # http://localhost:5173
```

Production build: `npm run build` (type-checks, then writes `dist/`). Preview it with `npm run preview`.

## Environment

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000/api/v1` | Backend base URL including `/api/v1` |
| `VITE_API_READ_TIMEOUT_MS` | `15000` | Timeout for read requests |
| `VITE_API_WORKFLOW_TIMEOUT_MS` | `120000` | Timeout for run / approve / reject / trigger / reset (agents run inside the request) |

The backend's CORS settings already allow `http://localhost:5173`.

## Structure

```
src/
  api/          axios client (timeouts, error normalisation) + one module per domain
  types/        TypeScript interfaces for verified backend responses
  hooks/        TanStack Query queries, mutations, query keys and invalidation
  config/       navigation + scenario display copy (names/descriptions only)
  layouts/      collapsible sidebar, header (breadcrumbs, backend/LLM status, approvals bell)
  components/   design-system primitives (ui/) and shared components (WorkflowTimeline, OptionCard, DataTable, …)
  pages/        Overview, Incidents, Incident detail, Investigation, Decision Center, Approvals,
                Execution, Communications, Learning & Insights, Audit Trail, What-if
```

## Known backend limitations reflected in the UI

- **What-if** returns one cost comparison per input set, not a ranked list of strategies. The page compares up to three sets side by side and makes no recommendation.
- **Audit filters:** only `incident_id` is filtered by the server. Agent, action, date and text filters run in the browser over the newest 500 events.
- **Workflow timestamps** are completion times only. The timeline shows "+time since previous event" and never invents start times.
- There is no authentication, so the profile chip is a static "Demo Operator".

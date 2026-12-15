import copy
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.agents.monitoring_agent import scan_incidents
from app.agents.tools import audit
from app.data.seed_data import reset_and_seed, trigger_scenario
from app.data.validation import validate_data
from app.errors import NotFoundError, ValidationFailedError
from app.models.domain_models import (
    ApprovalRequest, AuditLog, BusinessRule, Product, CustomerOrder, Delivery, ExecutionRun, Incident,
    IncidentGroup, IncidentHistory, Inventory, InventoryTransfer, OrderItem, PurchaseOrder, StockReservation,
    Supplier, SupplierPerformance, SupplierProduct, Warehouse,
)
from app.orchestration.service import WorkflowService
from app.schemas.contracts import (
    ApprovalDecision, ApprovalNote, DecisionWeights, DraftEdit, IncidentRunOutput, RejectionRequest, WhatIfRequest,
)
from app.services.anomaly_service import detect_supplier_anomalies
from app.services.rules_service import InvalidWeightsError, load_weights, save_weights
from app.simulation.cross_incident import group_related_incidents
from app.simulation.what_if_engine import compare_scenarios
from app.utils import utcnow

router = APIRouter(prefix="/api/v1")

TABLES = {
    "products": Product, "suppliers": Supplier, "supplier_products": SupplierProduct, "warehouses": Warehouse,
    "inventory": Inventory, "customer_orders": CustomerOrder, "order_items": OrderItem,
    "purchase_orders": PurchaseOrder, "supplier_performance": SupplierPerformance, "deliveries": Delivery,
    "incident_history": IncidentHistory, "business_rules": BusinessRule, "incident_groups": IncidentGroup,
    "incidents": Incident, "approval_requests": ApprovalRequest, "execution_runs": ExecutionRun,
    "inventory_transfers": InventoryTransfer, "stock_reservations": StockReservation, "audit_logs": AuditLog,
}
CLOSED_STATUSES = ("EXECUTED", "COMPLETE", "RESOLVED", "ESCALATED")


# ----- dependencies ------------------------------------------------------------
def get_db(request: Request):
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def get_workflow(request: Request) -> WorkflowService:
    return request.app.state.workflow


class Page:
    def __init__(self, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)) -> None:
        self.limit, self.offset = limit, offset


def paginate(query, page: Page, response: Response):
    response.headers["X-Total-Count"] = str(query.order_by(None).count())
    return query.offset(page.offset).limit(page.limit).all()


def _payload(record) -> dict:
    return {column.name: getattr(record, column.name) for column in record.__table__.columns}


def _incident_or_404(db: Session, incident_id: str) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident not found: {incident_id}")
    return incident


def _incident_row(db: Session, incident: Incident) -> dict:
    row = _payload(incident)
    order = db.get(CustomerOrder, incident.order_id) if incident.order_id else None
    product = db.get(Product, incident.product_id) if incident.product_id else None
    supplier = db.get(Supplier, incident.supplier_id) if incident.supplier_id else None
    evidence = incident.detection_evidence or {}
    row.update({
        "customer_name": order.customer_name if order else None,
        "sla_penalty_per_day": order.sla_penalty_per_day if order else None,
        "due_date": order.expected_delivery_date if order else None,
        "product_name": product.name if product else None,
        "supplier_name": supplier.name if supplier else None,
        "shortage_quantity": (incident.investigation or {}).get("shortage_quantity", evidence.get("shortage_quantity")),
    })
    return row


# ----- health & dashboard ----------------------------------------------------------
@router.get("/health", tags=["system"])
def health(request: Request, db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "mode": "local-first", "database": "ok", "workflow_store": "sqlite-checkpointer",
            "llm": request.app.state.llm.provider_status(probe=True)}


@router.get("/dashboard/summary", tags=["dashboard"])
def dashboard_summary(db: Session = Depends(get_db)):
    incidents = db.query(Incident).all()
    open_incidents = [i for i in incidents if i.status not in CLOSED_STATUSES]
    pending = db.query(ApprovalRequest).filter(ApprovalRequest.status == "PENDING").count()
    resolved = [i for i in incidents if i.status in ("EXECUTED", "COMPLETE", "RESOLVED")]
    penalties = {o.id: o.sla_penalty_per_day for o in db.query(CustomerOrder).all()}
    exposure = sum(penalties.get(i.order_id, 0) for i in open_incidents)
    return {
        "total_incidents": len(incidents), "open_incidents": len(open_incidents),
        "active_count": len(open_incidents), "pending_approvals": pending,
        "resolved_count": len(resolved), "escalated_count": sum(i.status == "ESCALATED" for i in incidents),
        "critical_count": sum(i.severity == "CRITICAL" for i in incidents),
        "high_priority_count": sum(i.priority_score >= 70 for i in incidents),
        "total_financial_exposure": round(exposure, 2),
        "average_rescue_priority_score": round(sum(i.priority_score for i in incidents) / max(1, len(incidents)), 2),
        "supplier_reliability": [{"supplier_id": s.id, "name": s.name, "score": s.reliability_score}
                                 for s in db.query(Supplier).order_by(Supplier.id)],
        "recent_agent_timeline": [_payload(a) for a in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(20)],
    }


# ----- incidents --------------------------------------------------------------------
@router.get("/incidents", tags=["incidents"])
def list_incidents(response: Response, severity: str | None = None, status: str | None = None,
                   supplier_id: str | None = None, type: str | None = None, page: Page = Depends(),
                   db: Session = Depends(get_db)):
    """`type` filters by scenario id. Total count is returned in the X-Total-Count header."""
    query = db.query(Incident)
    if severity:
        query = query.filter(Incident.severity == severity.upper())
    if status:
        query = query.filter(Incident.status == status.upper())
    if supplier_id:
        query = query.filter(Incident.supplier_id == supplier_id)
    if type:
        query = query.filter(Incident.scenario_id == type.upper())
    rows = paginate(query.order_by(Incident.id), page, response)
    return [_incident_row(db, i) for i in rows]


@router.post("/incidents/scan", tags=["incidents"])
def scan(db: Session = Depends(get_db)):
    return scan_incidents(db).model_dump(mode="json")


@router.get("/incidents/{incident_id}", tags=["incidents"])
def incident_detail(incident_id: str, db: Session = Depends(get_db), workflow: WorkflowService = Depends(get_workflow)):
    incident = _incident_or_404(db, incident_id)
    detail = _incident_row(db, incident)
    group = db.get(IncidentGroup, incident.group_id) if incident.group_id else None
    member_ids = list(group.member_incident_ids) if group else [incident.id]
    orders = []
    for member in db.query(Incident).filter(Incident.id.in_(member_ids)).order_by(Incident.id):
        order = db.get(CustomerOrder, member.order_id)
        item = db.query(OrderItem).filter_by(order_id=order.id, product_id=member.product_id).first()
        orders.append({"incident_id": member.id, "order_id": order.id, "customer_name": order.customer_name,
                       "due_date": order.expected_delivery_date, "sla_penalty_per_day": order.sla_penalty_per_day,
                       "quantity": item.quantity if item else None,
                       "fulfilled_quantity": item.fulfilled_quantity if item else None})
    detail.update({"group": _payload(group) if group else None, "orders": orders,
                   "workflow": workflow.status(incident_id)})
    return detail


@router.post("/incidents/{incident_id}/run", response_model=IncidentRunOutput, tags=["workflow"])
def run_incident(incident_id: str, restart: bool = False, workflow: WorkflowService = Depends(get_workflow)):
    """Run (or return the existing) workflow up to the human approval gate. restart=true discards it first."""
    return workflow.start(incident_id, restart=restart)


@router.get("/incidents/{incident_id}/workflow", tags=["workflow"])
def workflow_status(incident_id: str, workflow: WorkflowService = Depends(get_workflow)):
    return workflow.status(incident_id)


@router.get("/incidents/{incident_id}/cross-links", tags=["incidents"])
def cross_links(incident_id: str, db: Session = Depends(get_db)):
    try:
        return group_related_incidents(db, incident_id)
    except ValueError as exc:
        raise NotFoundError(str(exc)) from exc


@router.get("/incidents/{incident_id}/execution", tags=["execution"])
def execution_details(incident_id: str, db: Session = Depends(get_db)):
    incident = _incident_or_404(db, incident_id)
    group = db.get(IncidentGroup, incident.group_id) if incident.group_id else None
    ids = list(group.member_incident_ids) if group else [incident.id]
    runs = db.query(ExecutionRun).filter(ExecutionRun.incident_id.in_(ids)).order_by(ExecutionRun.started_at).all()
    return {"incident_id": incident_id, "runs": [
        {**_payload(run),
         "transfers": [_payload(t) for t in db.query(InventoryTransfer).filter_by(execution_id=run.id)],
         "reservations": [_payload(r) for r in db.query(StockReservation).filter_by(execution_id=run.id)],
         "purchase_orders": [_payload(p) for p in db.query(PurchaseOrder).filter_by(execution_id=run.id)]}
        for run in runs]}


@router.put("/incidents/{incident_id}/communications/{audience}", tags=["communication"])
def edit_draft(incident_id: str, audience: str, edit: DraftEdit, db: Session = Depends(get_db)):
    """Edit or mark a drafted message reviewed. Messages are never sent."""
    incident = _incident_or_404(db, incident_id)
    drafts = copy.deepcopy(incident.communications or [])
    target = next((d for d in drafts if d["audience"] == audience), None)
    if target is None:
        raise NotFoundError(f"No draft for audience '{audience}' on {incident_id}")
    target.update({"subject": edit.subject, "body": edit.body, "message": edit.body, "edited": True,
                   "status": "REVIEWED" if edit.reviewed else "EDITED", "sent": False,
                   "updated_at": utcnow().isoformat()})
    group_ids = incident.group_id and db.get(IncidentGroup, incident.group_id).member_incident_ids or [incident.id]
    for member in db.query(Incident).filter(Incident.id.in_(group_ids)):
        member.communications = copy.deepcopy(drafts)
    db.commit()
    audit(db, "human_review", "DRAFT_EDITED", {"audience": audience, "status": target["status"]}, incident_id)
    return target


# ----- simulation ---------------------------------------------------------------------
@router.post("/simulation/what-if", tags=["simulation"])
def what_if(request: WhatIfRequest, db: Session = Depends(get_db)):
    return compare_scenarios(db, **request.model_dump())


# ----- approvals ------------------------------------------------------------------------
@router.get("/approvals", tags=["approvals"])
def approvals(response: Response, status: str | None = Query(default=None), incident_id: str | None = None,
              page: Page = Depends(), db: Session = Depends(get_db)):
    query = db.query(ApprovalRequest)
    if status:
        query = query.filter(ApprovalRequest.status == status.upper())
    if incident_id:
        query = query.filter(ApprovalRequest.incident_id == incident_id)
    return [_payload(row) for row in paginate(query.order_by(ApprovalRequest.created_at.desc()), page, response)]


@router.get("/approvals/{approval_id}", tags=["approvals"])
def approval_detail(approval_id: str, db: Session = Depends(get_db)):
    approval = db.get(ApprovalRequest, approval_id)
    if approval is None:
        raise NotFoundError(f"Approval not found: {approval_id}")
    return _payload(approval)


@router.post("/approvals/{approval_id}/decide", tags=["approvals"])
def decide_approval(approval_id: str, decision: ApprovalDecision, workflow: WorkflowService = Depends(get_workflow)):
    if decision.decision == "REJECTED" and len(decision.reviewer_notes.strip()) < 3:
        raise ValidationFailedError("A rejection reason (reviewer_notes) of at least 3 characters is required")
    return workflow.decide(approval_id, decision.decision, decision.reviewer_notes)


@router.post("/approvals/{approval_id}/approve", tags=["approvals"])
def approve(approval_id: str, body: ApprovalNote | None = None, workflow: WorkflowService = Depends(get_workflow)):
    return workflow.decide(approval_id, "APPROVED", body.reviewer_notes if body else "")


@router.post("/approvals/{approval_id}/reject", tags=["approvals"])
def reject(approval_id: str, body: RejectionRequest, workflow: WorkflowService = Depends(get_workflow)):
    return workflow.decide(approval_id, "REJECTED", body.reason)


# ----- knowledge, settings, audit -----------------------------------------------------------
@router.get("/knowledge/history", tags=["knowledge"])
def history(response: Response, supplier_id: str | None = None, page: Page = Depends(), db: Session = Depends(get_db)):
    query = db.query(IncidentHistory)
    if supplier_id:
        query = query.filter(IncidentHistory.supplier_id == supplier_id)
    return [_payload(r) for r in paginate(query.order_by(IncidentHistory.resolved_at.desc()), page, response)]


@router.get("/knowledge/insights", tags=["knowledge"])
def insights(db: Session = Depends(get_db)):
    rows = db.query(IncidentHistory).all()
    patterns = []
    for supplier in db.query(Supplier).order_by(Supplier.id):
        mine = [r for r in rows if r.supplier_id == supplier.id]
        delays = [r.supplier_outcome["delay_days"] for r in mine if r.supplier_outcome and r.supplier_outcome.get("delay_days") is not None]
        variances = [r.actual_cost - r.estimated_cost for r in mine if r.actual_cost is not None and r.estimated_cost is not None]
        patterns.append({"supplier_id": supplier.id, "name": supplier.name, "reliability": supplier.reliability_score,
                         "incident_count": len(mine),
                         "average_delay_days": round(sum(delays) / len(delays), 1) if delays else None,
                         "average_cost_variance": round(sum(variances) / len(variances), 2) if variances else None})
    recommendations = []
    for incident in db.query(Incident).filter(Incident.learning.isnot(None)).order_by(Incident.id):
        for rec in incident.learning.get("recommendations", []):
            if rec not in recommendations:
                recommendations.append(rec)
    return {"supplier_patterns": patterns, "supplier_anomalies": [a.to_dict() for a in detect_supplier_anomalies(db)],
            "recommendations": recommendations, "rules_modified_automatically": False}


@router.get("/settings/decision-weights", tags=["settings"])
def get_weights(db: Session = Depends(get_db)):
    weights, source = load_weights(db)
    return {"weights": weights, "source": source, "total": round(sum(weights.values()), 6)}


@router.put("/settings/decision-weights", tags=["settings"])
def put_weights(weights: DecisionWeights, db: Session = Depends(get_db)):
    try:
        saved = save_weights(db, weights.model_dump())
    except InvalidWeightsError as exc:
        raise ValidationFailedError(str(exc)) from exc
    audit(db, "human_review", "WEIGHTS_UPDATED", {"weights": saved})
    return {"weights": saved, "source": "business_rules", "total": round(sum(saved.values()), 6)}


@router.get("/audit-logs", tags=["audit"])
def audit_logs(response: Response, incident_id: str | None = None, order: str = Query("desc", pattern="^(asc|desc)$"),
               page: Page = Depends(), db: Session = Depends(get_db)):
    query = db.query(AuditLog)
    if incident_id:
        query = query.filter(AuditLog.incident_id == incident_id)
    query = query.order_by(AuditLog.id.asc() if order == "asc" else AuditLog.id.desc())
    return [_payload(r) for r in paginate(query, page, response)]


@router.get("/suppliers/anomalies", tags=["monitoring"])
def supplier_anomalies(db: Session = Depends(get_db)):
    return [a.to_dict() for a in detect_supplier_anomalies(db)]


# ----- synthetic data control -------------------------------------------------------------------
@router.get("/data/validate", tags=["data"])
def validate(db: Session = Depends(get_db)):
    return validate_data(db)


@router.get("/data/{table_name}", tags=["data"])
def read_table(table_name: str, response: Response, page: Page = Depends(), db: Session = Depends(get_db)):
    model = TABLES.get(table_name)
    if model is None:
        raise NotFoundError(f"Unknown table: {table_name}", details={"tables": sorted(TABLES)})
    return {"table": table_name, "rows": [_payload(r) for r in paginate(db.query(model).order_by(*model.__table__.primary_key.columns), page, response)]}


@router.post("/data/reset", tags=["data"])
def reset_data(db: Session = Depends(get_db), workflow: WorkflowService = Depends(get_workflow)):
    purged = workflow.purge_all_threads()
    reset_and_seed(db)
    return {"status": "reset", "workflow_threads_purged": purged, "validation": validate_data(db)}


@router.post("/data/trigger-scenario/{scenario_id}", tags=["data"])
def trigger_data_scenario(scenario_id: str, db: Session = Depends(get_db)):
    try:
        records = trigger_scenario(db, scenario_id.upper())
    except ValueError as exc:
        raise NotFoundError(str(exc)) from exc
    return {"scenario_id": scenario_id.upper(), "incidents": [_payload(row) for row in records]}

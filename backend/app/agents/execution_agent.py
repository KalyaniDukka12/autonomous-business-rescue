"""Simulated, HITL-gated execution. Nothing is sent to a real ERP or supplier.

Safety properties:
  * runs only for an APPROVED approval (pending/rejected approvals are refused);
  * one ExecutionRun per approval (unique key) -> repeated approvals never execute twice;
  * every stock/PO/reservation change happens in ONE database transaction and is rolled back
    as a unit on any failure, after which the failure is recorded on the run and incident;
  * transfers, reservations and rescue POs carry deterministic keys, so they cannot be duplicated.
"""
import logging
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.tools import audit
from app.errors import ConflictError, ExecutionNotAllowedError, InsufficientStockError, NotFoundError
from app.models.domain_models import (
    ApprovalRequest, ExecutionRun, Incident, Inventory, InventoryTransfer, OrderItem, PurchaseOrder,
    StockReservation,
)
from app.services.inventory_service import allocate_by_priority, take_snapshot, validate_reservation
from app.services.rescue_context import RescueContext, build_context, update_incidents
from app.utils import utcnow

logger = logging.getLogger(__name__)


def execute_approved_action(db: Session, approval_id: str) -> dict:
    approval = db.get(ApprovalRequest, approval_id)
    if approval is None:
        raise NotFoundError(f"Approval not found: {approval_id}")
    if approval.status != "APPROVED":
        raise ExecutionNotAllowedError(f"Execution requires an APPROVED request (status is {approval.status})")
    existing = db.query(ExecutionRun).filter_by(approval_id=approval_id).first()
    if existing is not None:
        return _report_from_run(db, existing, idempotent=True)

    run = ExecutionRun(id=f"EXE-{approval_id.removeprefix('APR-')}", approval_id=approval_id,
                       incident_id=approval.incident_id, option_id=approval.selected_option,
                       status="IN_PROGRESS", steps=[], started_at=utcnow())
    db.add(run)
    try:
        db.commit()
    except IntegrityError:  # a concurrent request already claimed this approval
        db.rollback()
        return _report_from_run(db, db.query(ExecutionRun).filter_by(approval_id=approval_id).one(), idempotent=True)

    steps: list[dict] = []
    try:
        option = approval.option_snapshot
        if not option:
            raise ConflictError("Approval has no stored option to execute")
        context = build_context(db, approval.incident_id)
        report = _run_plan(db, run, option, context, steps)
        run.status, run.steps, run.finished_at = "COMPLETED", steps, utcnow()
        update_incidents(db, context, status="EXECUTED", execution=report)
        db.commit()
    except Exception as exc:
        db.rollback()  # undoes transfers, PO, reservations and fulfilled quantities together
        logger.error("Execution %s failed and was rolled back: %s", run.id, exc)
        return _record_failure(db, run.id, approval, exc, steps)
    audit(db, "execution", "ACTION_EXECUTED", {k: report[k] for k in ("execution_id", "option_id", "purchase_order_id",
                                                                      "reserved_quantity")}, approval.incident_id)
    return report


def _run_plan(db: Session, run: ExecutionRun, option: dict, context: RescueContext, steps: list[dict]) -> dict:
    plan = option["plan"]
    transfers = _apply_transfers(db, run, context, plan["transfers"], steps)
    purchase_order_id, reused = _create_rescue_purchase_order(db, run, context, plan.get("procurement"), steps)
    reservations = _reserve_stock(db, run, context, plan, steps)
    if plan.get("wait_purchase_order_id"):
        steps.append({"step": "wait_for_purchase_order", "purchase_order_id": plan["wait_purchase_order_id"],
                      "note": "No new purchase order created; relying on the existing delayed order."})
    procurement_cost = plan["procurement"]["total_cost"] if plan.get("procurement") else 0.0
    transfer_cost = sum(t["cost"] for t in transfers)
    sla_penalty = option["cost_breakdown"]["sla_penalty"]
    return {
        "status": "EXECUTED", "execution_id": run.id, "option_id": option["option_id"], "simulated": True,
        "purchase_order_id": purchase_order_id, "purchase_order_reused": reused, "transfers": transfers,
        "reservations": reservations, "reserved_quantity": sum(r["quantity"] for r in reservations),
        "steps": steps, "idempotent": False, "estimated_cost": option["cost"],
        "actual_cost": round(procurement_cost + transfer_cost + sla_penalty, 2),
        "member_incident_ids": [i.id for i in context.incidents],
    }


def _apply_transfers(db: Session, run: ExecutionRun, context: RescueContext, legs: list[dict],
                     steps: list[dict]) -> list[dict]:
    applied = []
    for leg in legs:
        snapshot = take_snapshot(db, context.product.id)
        ok, reason = validate_reservation(snapshot, leg["source"], leg["quantity"])
        if not ok:
            raise InsufficientStockError(f"Transfer {leg['source']} -> {leg['destination']} blocked: {reason}")
        source = db.query(Inventory).filter_by(product_id=context.product.id, warehouse_id=leg["source"]).one()
        target = db.query(Inventory).filter_by(product_id=context.product.id, warehouse_id=leg["destination"]).one()
        source.quantity -= leg["quantity"]
        target.quantity += leg["quantity"]
        db.add(InventoryTransfer(execution_id=run.id, product_id=context.product.id,
                                 source_warehouse_id=leg["source"], destination_warehouse_id=leg["destination"],
                                 quantity=leg["quantity"], cost=leg["cost"]))
        db.flush()
        applied.append({"source": leg["source"], "destination": leg["destination"], "quantity": leg["quantity"],
                        "cost": leg["cost"]})
        steps.append({"step": "transfer", **applied[-1]})
    return applied


def _create_rescue_purchase_order(db: Session, run: ExecutionRun, context: RescueContext, procurement: dict | None,
                                  steps: list[dict]) -> tuple[str | None, bool]:
    if not procurement:
        return None, False
    key = context.group.id if context.group else context.incident.id
    po_id = f"PO-RESCUE-{key}"
    if db.get(PurchaseOrder, po_id) is not None:  # consolidated or previously created: never duplicate
        steps.append({"step": "purchase_order_reused", "purchase_order_id": po_id})
        return po_id, True
    now = utcnow()
    db.add(PurchaseOrder(id=po_id, supplier_id=procurement["supplier_id"], product_id=context.product.id,
                         quantity=procurement["quantity"], order_date=now,
                         expected_delivery_date=now + timedelta(days=procurement["lead_days"]),
                         status="SIMULATED", delay_days=0, purpose="RESCUE",
                         unit_price=procurement["unit_price"], execution_id=run.id))
    db.flush()
    steps.append({"step": "purchase_order", "purchase_order_id": po_id, "supplier_id": procurement["supplier_id"],
                  "quantity": procurement["quantity"]})
    return po_id, False


def _reserve_stock(db: Session, run: ExecutionRun, context: RescueContext, plan: dict, steps: list[dict]) -> list[dict]:
    snapshot = take_snapshot(db, context.product.id)
    available = snapshot.available(context.destination)
    expected = sum(plan.get("reservation_preview", {}).values())
    if available < expected:
        raise InsufficientStockError(f"{context.destination} has {available} unreserved units but the approved plan "
                                     f"expects to reserve {expected}")
    allocation = allocate_by_priority(context.members, available)
    reservations = []
    row = db.query(Inventory).filter_by(product_id=context.product.id, warehouse_id=context.destination).one()
    for member in context.members:
        quantity = allocation.get(member.order_id, 0)
        if quantity <= 0:
            continue
        ok, reason = validate_reservation(take_snapshot(db, context.product.id), context.destination, quantity)
        if not ok:
            raise InsufficientStockError(reason)
        row.reserved_quantity += quantity
        item = db.query(OrderItem).filter_by(order_id=member.order_id, product_id=context.product.id).one()
        item.fulfilled_quantity = min(item.quantity, item.fulfilled_quantity + quantity)
        db.add(StockReservation(execution_id=run.id, order_id=member.order_id, product_id=context.product.id,
                                warehouse_id=context.destination, quantity=quantity))
        db.flush()
        reservations.append({"order_id": member.order_id, "warehouse_id": context.destination, "quantity": quantity})
        steps.append({"step": "reserve", **reservations[-1]})
    return reservations


def _record_failure(db: Session, run_id: str, approval: ApprovalRequest, exc: Exception, steps: list[dict]) -> dict:
    run = db.get(ExecutionRun, run_id)
    run.status, run.error, run.steps, run.finished_at = "FAILED", str(exc), steps, utcnow()
    report = {"status": "FAILED", "execution_id": run.id, "option_id": run.option_id, "simulated": True,
              "error": str(exc), "rolled_back": True, "steps": steps, "idempotent": False}
    members = db.query(Incident).filter(Incident.id == approval.incident_id).all()
    group_id = members[0].group_id if members else None
    if group_id:
        members = db.query(Incident).filter(Incident.group_id == group_id).all()
    for incident in members:
        incident.status, incident.execution = "EXECUTION_FAILED", report
    db.commit()
    audit(db, "execution", "EXECUTION_FAILED", {"execution_id": run.id, "error": str(exc)}, approval.incident_id)
    return report


def _report_from_run(db: Session, run: ExecutionRun, idempotent: bool) -> dict:
    incident = db.get(Incident, run.incident_id)
    base = dict(incident.execution or {})
    base.update({"status": base.get("status", run.status), "execution_id": run.id, "idempotent": idempotent})
    return base

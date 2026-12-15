import pytest

from app.agents import execution_agent
from app.agents.decision_agent import make_decision
from app.agents.execution_agent import execute_approved_action
from app.agents.investigation_agent import investigate
from app.data.seed_data import trigger_scenario
from app.errors import ExecutionNotAllowedError, NotFoundError
from app.models.domain_models import (
    ApprovalRequest, ExecutionRun, Incident, Inventory, InventoryTransfer, OrderItem, PurchaseOrder, StockReservation,
)
from tests.conftest import approve_pending


def prepare(db, scenario_id="SCENARIO_1", index=0, approve=True):
    incident = trigger_scenario(db, scenario_id)[index]
    investigate(db, incident.id)
    report = make_decision(db, incident.id, thread_id="test-thread")
    if approve:
        approve_pending(db, report["approval_id"])
    return incident, report


def stock(db, product_id):
    db.expire_all()
    return {r.warehouse_id: (r.quantity, r.reserved_quantity)
            for r in db.query(Inventory).filter_by(product_id=product_id)}


def side_effects(db):
    db.expire_all()
    return (db.query(PurchaseOrder).filter_by(purpose="RESCUE").count(), db.query(InventoryTransfer).count(),
            db.query(StockReservation).count())


def test_successful_execution_applies_every_change_atomically(seeded):
    _, report = prepare(seeded)
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["status"] == "EXECUTED" and result["simulated"] and not result["idempotent"]
    assert result["option_id"] == "HYBRID_TRANSFER_SUPPLIER_SUP-003"
    po = seeded.get(PurchaseOrder, "PO-RESCUE-INC-1001")
    assert (po.supplier_id, po.quantity, po.status, po.purpose, po.unit_price) == ("SUP-003", 100, "SIMULATED", "RESCUE", 2304.0)
    assert stock(seeded, "PROD-101") == {"WH-001": (400, 400), "WH-002": (0, 0), "WH-003": (0, 0)}
    assert result["transfers"] == [{"source": "WH-002", "destination": "WH-001", "quantity": 100, "cost": 1800.0}]
    assert result["reservations"] == [{"order_id": "ORD-1024", "warehouse_id": "WH-001", "quantity": 400}]
    assert seeded.query(OrderItem).filter_by(order_id="ORD-1024").one().fulfilled_quantity == 400
    assert seeded.get(Incident, "INC-1001").status == "EXECUTED"
    run = seeded.query(ExecutionRun).one()
    assert run.status == "COMPLETED" and run.approval_id == report["approval_id"] and run.error is None
    assert result["estimated_cost"] == result["actual_cost"] == 232200.0


def test_repeated_execution_never_duplicates_pos_transfers_or_reservations(seeded):
    _, report = prepare(seeded)
    first = execute_approved_action(seeded, report["approval_id"])
    before = (stock(seeded, "PROD-101"), side_effects(seeded))
    for _ in range(3):
        again = execute_approved_action(seeded, report["approval_id"])
        assert again["idempotent"] is True and again["status"] == "EXECUTED"
        assert again["purchase_order_id"] == first["purchase_order_id"]
    assert (stock(seeded, "PROD-101"), side_effects(seeded)) == before == (
        {"WH-001": (400, 400), "WH-002": (0, 0), "WH-003": (0, 0)}, (1, 1, 1))
    assert seeded.query(ExecutionRun).count() == 1


def test_execution_requires_an_approved_request(seeded):
    _, report = prepare(seeded, approve=False)
    with pytest.raises(ExecutionNotAllowedError, match="PENDING"):
        execute_approved_action(seeded, report["approval_id"])
    approve_pending(seeded, report["approval_id"], "REJECTED", "no")
    with pytest.raises(ExecutionNotAllowedError, match="REJECTED"):
        execute_approved_action(seeded, report["approval_id"])
    with pytest.raises(NotFoundError):
        execute_approved_action(seeded, "APR-DOESNOTEXIST")
    assert side_effects(seeded) == (0, 0, 0) and seeded.query(ExecutionRun).count() == 0
    assert stock(seeded, "PROD-101") == {"WH-001": (300, 0), "WH-002": (100, 0), "WH-003": (0, 0)}


def test_insufficient_stock_at_execution_time_fails_cleanly(seeded):
    _, report = prepare(seeded)
    seeded.query(Inventory).filter_by(product_id="PROD-101", warehouse_id="WH-002").one().quantity = 50
    seeded.commit()
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["status"] == "FAILED" and result["rolled_back"] and "WH-002" in result["error"]
    assert stock(seeded, "PROD-101") == {"WH-001": (300, 0), "WH-002": (50, 0), "WH-003": (0, 0)}
    assert side_effects(seeded) == (0, 0, 0)
    run = seeded.query(ExecutionRun).one()
    assert run.status == "FAILED" and "WH-002" in run.error
    assert seeded.get(Incident, "INC-1001").status == "EXECUTION_FAILED"
    assert seeded.get(ApprovalRequest, report["approval_id"]).status == "APPROVED"


def test_reservation_shortfall_after_transfer_is_detected_and_rolled_back(seeded):
    _, report = prepare(seeded)
    seeded.query(Inventory).filter_by(product_id="PROD-101", warehouse_id="WH-001").one().quantity = 250
    seeded.commit()  # the transfer is still possible, but 350 < the 400 the plan expects to reserve
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["status"] == "FAILED" and "expects to reserve 400" in result["error"]
    assert stock(seeded, "PROD-101") == {"WH-001": (250, 0), "WH-002": (100, 0), "WH-003": (0, 0)}
    assert side_effects(seeded) == (0, 0, 0)


def test_failure_while_creating_the_purchase_order_rolls_back_the_transfer(seeded, monkeypatch):
    _, report = prepare(seeded)

    def boom(*args, **kwargs):
        raise RuntimeError("purchasing system unavailable")

    monkeypatch.setattr(execution_agent, "_create_rescue_purchase_order", boom)
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["status"] == "FAILED" and "purchasing system unavailable" in result["error"]
    assert [s["step"] for s in result["steps"]] == ["transfer"]  # the transfer had been applied inside the transaction
    assert stock(seeded, "PROD-101") == {"WH-001": (300, 0), "WH-002": (100, 0), "WH-003": (0, 0)}
    assert side_effects(seeded) == (0, 0, 0)


def test_failure_during_inventory_transfer_rolls_back_partial_updates(seeded, monkeypatch):
    _, report = prepare(seeded)
    original = execution_agent._apply_transfers

    def apply_then_fail(db, run, context, legs, steps):
        original(db, run, context, legs, steps)
        raise RuntimeError("carrier booking failed")

    monkeypatch.setattr(execution_agent, "_apply_transfers", apply_then_fail)
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["status"] == "FAILED" and result["rolled_back"]
    assert stock(seeded, "PROD-101") == {"WH-001": (300, 0), "WH-002": (100, 0), "WH-003": (0, 0)}  # no double deduction
    assert side_effects(seeded) == (0, 0, 0)
    # a repeated request returns the recorded failure; it never re-applies anything
    again = execute_approved_action(seeded, report["approval_id"])
    assert again["status"] == "FAILED" and again["idempotent"] is True
    assert side_effects(seeded) == (0, 0, 0) and seeded.query(ExecutionRun).count() == 1


def test_pure_transfer_creates_no_purchase_order(seeded):
    _, report = prepare(seeded, "SCENARIO_4")
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["purchase_order_id"] is None
    assert stock(seeded, "PROD-112") == {"WH-001": (120, 120), "WH-002": (0, 0), "WH-003": (70, 0)}
    assert side_effects(seeded) == (0, 1, 1)


def test_wait_option_creates_no_new_po_and_reserves_available_stock(seeded):
    incident = trigger_scenario(seeded, "SCENARIO_3")[0]
    investigate(seeded, incident.id)
    report = make_decision(seeded, incident.id)
    approval = seeded.get(ApprovalRequest, report["approval_id"])
    wait = next(o for o in report["options"] if o["option_id"] == "WAIT_PRIMARY")
    approval.selected_option, approval.option_snapshot, approval.status = "WAIT_PRIMARY", wait, "APPROVED"
    seeded.commit()
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["status"] == "EXECUTED" and result["purchase_order_id"] is None
    assert result["reserved_quantity"] == 20
    assert any(s["step"] == "wait_for_purchase_order" for s in result["steps"])
    assert side_effects(seeded) == (0, 0, 1)


def test_group_execution_makes_one_po_and_reserves_by_order_priority(seeded):
    seeded.query(Inventory).filter_by(product_id="PROD-102", warehouse_id="WH-001").one().quantity = 100
    seeded.commit()
    incident, report = prepare(seeded, "SCENARIO_2")
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["status"] == "EXECUTED"
    assert result["reservations"] == [{"order_id": "ORD-1028", "warehouse_id": "WH-001", "quantity": 60},
                                      {"order_id": "ORD-1031", "warehouse_id": "WH-001", "quantity": 40}]
    pos = seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").all()
    assert [(p.id, p.quantity) for p in pos] == [("PO-RESCUE-GRP-01", 100)]
    assert {i.status for i in seeded.query(Incident)} == {"EXECUTED"}
    fulfilled = {i.order_id: i.fulfilled_quantity for i in seeded.query(OrderItem).filter(OrderItem.order_id.in_(["ORD-1025", "ORD-1028", "ORD-1031"]))}
    assert fulfilled == {"ORD-1025": 0, "ORD-1028": 60, "ORD-1031": 40}
    assert stock(seeded, "PROD-102")["WH-001"] == (100, 100)


def test_existing_rescue_po_for_the_same_group_is_reused_not_duplicated(seeded):
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    seeded.add(PurchaseOrder(id="PO-RESCUE-INC-1001", supplier_id="SUP-003", product_id="PROD-101", quantity=100,
                             order_date=now, expected_delivery_date=now, status="SIMULATED", purpose="RESCUE"))
    seeded.commit()
    _, report = prepare(seeded)
    result = execute_approved_action(seeded, report["approval_id"])
    assert result["purchase_order_reused"] is True and seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").count() == 1

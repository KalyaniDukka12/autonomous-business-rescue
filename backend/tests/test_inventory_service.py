import pytest

from app.services.inventory_service import (
    DemandMember, InventorySnapshot, WarehouseStock, allocate_by_priority, assess_demand,
    assess_shortage, plan_transfers, take_snapshot, transfer_feasibility, validate_reservation,
)
from app.services.rescue_context import build_context
from app.services.rules_service import RuleSet, default_rule_values
from app.data.seed_data import SCENARIOS, trigger_scenario


def rules(**overrides) -> RuleSet:
    values = default_rule_values()
    values.update(overrides)
    return RuleSet(values)


def snapshot(**stock) -> InventorySnapshot:
    """snapshot(W1=(on_hand, reserved), ...)"""
    return InventorySnapshot("PROD-X", {wh: WarehouseStock(wh, on_hand, reserved)
                                        for wh, (on_hand, reserved) in stock.items()})


def test_available_excludes_reserved_and_never_goes_negative():
    snap = snapshot(WH1=(100, 30), WH2=(10, 40))
    assert snap.available("WH1") == 70
    assert snap.available("WH2") == 0
    assert snap.available("UNKNOWN") == 0
    assert snap.network_available == 70


def test_shortage_counts_local_then_transfers_without_double_counting():
    snap = snapshot(WH1=(300, 0), WH2=(100, 0), WH3=(0, 0))
    result = assess_shortage(snap, "WH1", 500, rules())
    assert (result.local_available, result.transferable, result.shortage, result.local_gap) == (300, 100, 100, 200)
    assert result.local_available + result.transferable <= result.network_available


def test_reserved_stock_is_not_transferable():
    snap = snapshot(WH1=(10, 0), WH2=(100, 70))
    result = assess_shortage(snap, "WH1", 60, rules())
    assert result.transferable == 30
    assert result.shortage == 20


def test_donor_retain_and_transfer_cap_rules_apply():
    snap = snapshot(WH1=(0, 0), WH2=(100, 0), WH3=(100, 0))
    assert plan_transfers(snap, "WH1", 150, rules(DONOR_RETAIN_UNITS=20)).quantity == 150
    assert plan_transfers(snap, "WH1", 200, rules(DONOR_RETAIN_UNITS=20)).quantity == 160
    assert plan_transfers(snap, "WH1", 200, rules(MAX_TRANSFER_UNITS=120)).quantity == 120


def test_transfer_plan_prefers_hub_with_most_spare_stock_and_costs_units():
    snap = snapshot(WH1=(0, 0), WH2=(50, 0), WH3=(150, 0))
    plan = plan_transfers(snap, "WH1", 180, rules(TRANSFER_COST=10))
    assert [(leg.source, leg.quantity) for leg in plan.legs] == [("WH3", 150), ("WH2", 30)]
    assert plan.cost == 1800


def test_transfer_feasibility_reports_partial_capacity():
    snap = snapshot(WH1=(0, 0), WH2=(40, 0))
    assert transfer_feasibility(snap, "WH1", 40, rules()).feasible
    partial = transfer_feasibility(snap, "WH1", 100, rules())
    assert not partial.feasible and partial.plan.quantity == 40
    assert transfer_feasibility(snap, "WH1", 0, rules()).feasible


def test_reservation_validation_blocks_overcommitment():
    snap = snapshot(WH1=(100, 90))
    assert validate_reservation(snap, "WH1", 10) == (True, "ok")
    assert validate_reservation(snap, "WH1", 11)[0] is False
    assert validate_reservation(snap, "WH1", -1)[0] is False


def test_allocation_follows_priority_and_never_exceeds_supply():
    members = [DemandMember("A", 80, 1800, None), DemandMember("B", 60, 1500, None)]
    assert allocate_by_priority(members, 100) == {"A": 80, "B": 20}
    assert allocate_by_priority(members, 0) == {"A": 0, "B": 0}


def test_snapshot_round_trips_through_json():
    snap = snapshot(WH1=(10, 2), WH2=(5, 0))
    assert InventorySnapshot.from_dict(snap.to_dict()) == snap


@pytest.mark.parametrize("scenario_id, requirement, local, transferable, shortage", [
    ("SCENARIO_1", 500, 300, 100, 100),
    ("SCENARIO_2", 200, 0, 0, 200),   # three orders consolidated: 80 + 60 + 60
    ("SCENARIO_3", 70, 20, 0, 50),
    ("SCENARIO_4", 120, 40, 80, 0),
    ("SCENARIO_5", 40, 5, 0, 35),
])
def test_demo_scenarios_have_consistent_shortage_everywhere(seeded, scenario_id, requirement, local,
                                                            transferable, shortage):
    incidents = trigger_scenario(seeded, scenario_id)
    order_ids = SCENARIOS[scenario_id]["orders"]
    product_id = incidents[0].product_id
    assessment, _ = assess_demand(seeded, product_id, "WH-001", order_ids)
    assert (assessment.requirement, assessment.local_available, assessment.transferable,
            assessment.shortage) == (requirement, local, transferable, shortage)
    context = build_context(seeded, incidents[0].id)
    assert context.assessment.shortage == shortage


def test_one_snapshot_is_reused_even_if_stock_changes(seeded):
    incident = trigger_scenario(seeded, "SCENARIO_1")[0]
    snap = take_snapshot(seeded, "PROD-101")
    before = build_context(seeded, incident.id, snapshot=snap).assessment.shortage
    from app.models.domain_models import Inventory
    seeded.query(Inventory).filter_by(product_id="PROD-101", warehouse_id="WH-002").one().quantity = 0
    seeded.commit()
    assert build_context(seeded, incident.id, snapshot=snap).assessment.shortage == before == 100
    assert build_context(seeded, incident.id).assessment.shortage == 200

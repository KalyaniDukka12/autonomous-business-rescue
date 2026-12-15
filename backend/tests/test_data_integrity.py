import pytest

from app.data.seed_data import SCENARIOS, reset_and_seed, trigger_scenario
from app.data.validation import validate_data
from app.models.domain_models import (
    Incident, IncidentHistory, Inventory, PurchaseOrder, SupplierPerformance, SupplierProduct,
)


@pytest.mark.parametrize("scenario_id", list(SCENARIOS))
def test_demo_scenario_data_and_relationships(seeded, scenario_id):
    assert validate_data(seeded)["valid"]
    incidents = trigger_scenario(seeded, scenario_id)
    assert [i.order_id for i in incidents] == SCENARIOS[scenario_id]["orders"]
    assert all(i.product_id for i in incidents)


def test_scenario_inventory_matches_demo_requirements(seeded):
    stock = {(r.product_id, r.warehouse_id): r.quantity for r in seeded.query(Inventory)}
    assert [stock[("PROD-101", hub)] for hub in ("WH-001", "WH-002")] == [300, 100]
    assert stock[("PROD-108", "WH-001")] == 20 and stock[("PROD-108", "WH-002")] == 0
    assert (stock[("PROD-112", "WH-001")], stock[("PROD-112", "WH-003")]) == (40, 150)
    assert sum(stock[("PROD-115", hub)] for hub in ("WH-002", "WH-003")) == 0 and stock[("PROD-115", "WH-001")] == 5


def test_delayed_purchase_orders_and_catalog_are_seeded(seeded):
    delayed = {p.id: (p.product_id, p.quantity, p.delay_days) for p in seeded.query(PurchaseOrder)}
    assert delayed["PO-001"] == ("PROD-101", 200, 3) and delayed["PO-002"] == ("PROD-102", 200, 3)
    catalog = {(c.supplier_id, c.product_id): c for c in seeded.query(SupplierProduct)}
    assert catalog[("SUP-002", "PROD-101")].expedite_premium_pct == 0.15
    assert catalog[("SUP-003", "PROD-101")].lead_time_days == 1
    assert catalog[("SUP-003", "PROD-115")].available_capacity == 0


def test_supplier_history_and_past_incidents_are_seeded(seeded):
    assert seeded.query(IncidentHistory).count() >= 8
    assert seeded.query(SupplierPerformance).filter_by(supplier_id="SUP-001").count() == 12


def test_retriggering_scenario_is_idempotent(seeded):
    first = trigger_scenario(seeded, "SCENARIO_1")
    second = trigger_scenario(seeded, "SCENARIO_1")
    assert [i.id for i in first] == [i.id for i in second]
    assert seeded.query(Incident).count() == 1


def test_reset_restores_clean_state(seeded):
    trigger_scenario(seeded, "SCENARIO_2")
    reset_and_seed(seeded)
    assert seeded.query(Incident).count() == 0
    assert validate_data(seeded)["valid"]

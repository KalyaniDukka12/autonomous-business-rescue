from app.data.seed_data import trigger_scenario
from app.models.domain_models import AuditLog, Incident, IncidentGroup
from app.services.rescue_context import build_context
from app.simulation.cross_incident import group_open_incidents, group_related_incidents


def test_scenario_two_incidents_share_group_with_recorded_reasons(seeded):
    incidents = trigger_scenario(seeded, "SCENARIO_2")
    assert {i.group_id for i in incidents} == {"GRP-01"}
    group = seeded.get(IncidentGroup, "GRP-01")
    assert group.member_incident_ids == ["INC-1002", "INC-1003", "INC-1004"] and group.lead_incident_id == "INC-1002"
    assert {r["signal"] for r in group.rationale} == {"shared_purchase_order", "same_supplier_and_product"}
    assert all(r["incident_ids"] == ["INC-1002", "INC-1003", "INC-1004"] for r in group.rationale)
    log = seeded.query(AuditLog).filter_by(action="INCIDENTS_GROUPED").one()
    assert log.details["group_id"] == "GRP-01" and log.details["rationale"]


def test_same_supplier_different_product_is_related_but_not_grouped(seeded):
    trigger_scenario(seeded, "SCENARIO_1")
    trigger_scenario(seeded, "SCENARIO_2")
    assert seeded.get(Incident, "INC-1001").group_id is None
    links = group_related_incidents(seeded, "INC-1001")
    assert links["group_id"] is None and links["incident_ids"] == ["INC-1001"]
    assert links["related_supplier_incident_ids"] == ["INC-1002", "INC-1003", "INC-1004"]
    assert "not consolidated" in links["note"]


def test_incidents_without_a_shared_supply_signal_are_never_grouped(seeded):
    for scenario in ("SCENARIO_3", "SCENARIO_4", "SCENARIO_5"):
        trigger_scenario(seeded, scenario)
    assert seeded.query(IncidentGroup).count() == 0
    assert group_related_incidents(seeded, "INC-1044")["related_supplier_incident_ids"] == []


def test_different_fulfilment_hubs_are_not_consolidated(seeded):
    from app.models.domain_models import CustomerOrder
    seeded.get(CustomerOrder, "ORD-1028").fulfillment_warehouse_id = "WH-002"
    seeded.commit()
    trigger_scenario(seeded, "SCENARIO_2")
    assert seeded.get(Incident, "INC-1003").group_id is None
    assert seeded.get(Incident, "INC-1002").group_id == seeded.get(Incident, "INC-1004").group_id == "GRP-01"
    assert seeded.get(IncidentGroup, "GRP-01").member_incident_ids == ["INC-1002", "INC-1004"]


def test_grouping_is_idempotent_and_auditable(seeded):
    trigger_scenario(seeded, "SCENARIO_2")
    for _ in range(3):
        group_open_incidents(seeded)
    assert seeded.query(IncidentGroup).count() == 1
    assert seeded.query(AuditLog).filter_by(action="INCIDENTS_GROUPED").count() == 1


def test_consolidated_demand_is_counted_once_and_keeps_order_priorities(seeded):
    trigger_scenario(seeded, "SCENARIO_2")
    for incident_id in ("INC-1002", "INC-1003", "INC-1004"):
        context = build_context(seeded, incident_id)
        assert context.assessment.requirement == 200 and context.assessment.shortage == 200
        assert [m.order_id for m in context.members] == ["ORD-1028", "ORD-1031", "ORD-1025"]  # highest SLA penalty first
        assert context.total_penalty_per_day == 4500
        assert context.destination == "WH-001"

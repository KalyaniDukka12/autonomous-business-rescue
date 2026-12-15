from app.agents.learning_agent import find_similar_incidents, learn_from_incident
from app.data.seed_data import trigger_scenario
from app.models.domain_models import BusinessRule, Incident, IncidentHistory


def rule_values(db):
    db.expire_all()
    return {r.id: r.value for r in db.query(BusinessRule)}


def test_similar_incidents_are_ranked_with_scores_and_evidence(seeded):
    text = "Customs delay on SUP-001 laptop purchase order, VIP bank order at risk, hybrid transfer plus backup supplier"
    similar = find_similar_incidents(seeded, text, "SUP-001", "PROD-101", None, 0.05)
    assert similar and [s["similarity"] for s in similar] == sorted((s["similarity"] for s in similar), reverse=True)
    top = similar[0]
    assert top["history_id"] in {"HIST-0901", "HIST-0906"} and top["supplier_id"] == "SUP-001"
    assert top["strategy"] and top["summary"] and top["estimated_cost"] is not None and "delay_days" in top["outcome"]
    assert all(s["supplier_id"] == "SUP-001" or s["product_id"] == "PROD-101" for s in similar)  # SQL pre-filter


def test_similarity_threshold_and_empty_history_are_handled(seeded):
    assert find_similar_incidents(seeded, "completely unrelated gardening topic", "SUP-001", None, None, 0.5) == []
    seeded.query(IncidentHistory).delete()
    seeded.commit()
    assert find_similar_incidents(seeded, "anything", "SUP-001", "PROD-101", None, 0.1) == []


def test_learning_records_outcome_cost_strategy_duration_and_supplier_result(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    before = rule_values(seeded)
    started = workflow.start("INC-1001")
    result = workflow.decide(started["approval_id"], "APPROVED")["learning"]

    row = seeded.get(IncidentHistory, "HIST-INC-1001")
    assert row.selected_strategy == "HYBRID_TRANSFER_SUPPLIER" and row.supplier_id == "SUP-001"
    assert row.estimated_cost == row.actual_cost == 232200.0
    assert row.resolution_hours is not None and row.resolution_hours >= 0
    assert row.supplier_outcome["anomaly_severity"] == "CRITICAL" and row.supplier_outcome["on_time"] is True
    assert result["similar_incidents"] and all(s["similarity"] >= 0.1 for s in result["similar_incidents"])
    assert any("SUP-001 appears in 5 earlier incidents" in r for r in result["recommendations"])
    assert any("PROD-101" in r and "safety-stock" in r for r in result["recommendations"])
    # recommendations only: no rule or weight is changed by learning
    assert result["rules_modified"] is False and rule_values(seeded) == before


def test_relearning_updates_the_same_history_row(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_4")
    workflow.decide(workflow.start("INC-1044")["approval_id"], "APPROVED")
    count = seeded.query(IncidentHistory).count()
    learn_from_incident(seeded, "INC-1044")
    learn_from_incident(seeded, "INC-1044")
    assert seeded.query(IncidentHistory).count() == count
    assert seeded.get(IncidentHistory, "HIST-INC-1044").selected_strategy == "WAREHOUSE_TRANSFER"


def test_escalated_incidents_are_recorded_without_fabricated_costs(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_5")
    workflow.start("INC-1045")
    row = seeded.get(IncidentHistory, "HIST-INC-1045")
    assert row.selected_strategy == "ESCALATED" and row.actual_cost is None and row.estimated_cost is None
    assert row.supplier_outcome["on_time"] is False


def test_consolidated_incidents_produce_one_history_record_and_shared_learning(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_2")
    workflow.decide(workflow.start("INC-1002")["approval_id"], "APPROVED")
    assert seeded.query(IncidentHistory).filter(IncidentHistory.id.like("HIST-INC-%")).count() == 1
    seeded.expire_all()
    assert all(i.learning and i.resolved_at for i in seeded.query(Incident))
    assert "INC-1003" in seeded.get(IncidentHistory, "HIST-INC-1002").summary

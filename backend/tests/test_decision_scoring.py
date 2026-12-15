import pytest

from app.agents.decision_agent import make_decision
from app.agents.investigation_agent import investigate
from app.data.seed_data import trigger_scenario
from app.models.domain_models import ApprovalRequest, BusinessRule, Incident
from app.services.rules_service import (
    InvalidWeightsError, default_rule_values, load_weights, save_weights, validate_weights, WEIGHT_KEYS,
)
from app.simulation.what_if_engine import compare_scenarios
from app.errors import NotFoundError, ValidationFailedError
from tests.conftest import approve_pending

DEFAULT = {"cost_efficiency": .25, "delivery_feasibility": .25, "supplier_reliability": .15,
           "customer_impact": .20, "operational_risk": .15}


def decide(db, scenario_id, index=0):
    incident = trigger_scenario(db, scenario_id)[index]
    investigate(db, incident.id)
    return make_decision(db, incident.id)


def by_id(report):
    return {o["option_id"]: o for o in report["options"]}


def test_default_weights_match_specification_and_sum_to_one(seeded):
    weights, source = load_weights(seeded)
    assert weights == DEFAULT and source == "business_rules"
    assert abs(sum(weights.values()) - 1.0) < 1e-9


@pytest.mark.parametrize("bad", [
    {**DEFAULT, "cost_efficiency": .5},                 # sums to 125%
    {**DEFAULT, "customer_impact": -.2, "cost_efficiency": .65},
    {"cost_efficiency": 1.0},                           # missing criteria
])
def test_invalid_weights_are_rejected(bad):
    with pytest.raises(InvalidWeightsError):
        validate_weights(bad)


def test_weights_are_configurable_and_change_the_outcome(seeded):
    cost_only = {"cost_efficiency": 1.0, "delivery_feasibility": 0, "supplier_reliability": 0,
                 "customer_impact": 0, "operational_risk": 0}
    save_weights(seeded, cost_only)
    report = decide(seeded, "SCENARIO_1")
    assert report["recommended_option"] == "WAIT_PRIMARY"
    assert report["weights"] == cost_only


def test_invalid_stored_weights_fall_back_to_defaults_and_say_so(seeded):
    seeded.get(BusinessRule, "WEIGHT_COST").value = 0.9
    seeded.commit()
    weights, source = load_weights(seeded)
    assert weights == DEFAULT and "defaults" in source
    assert decide(seeded, "SCENARIO_1")["weights_source"] == source


def test_scores_are_normalised_and_explainable(seeded):
    report = decide(seeded, "SCENARIO_1")
    for option in report["options"]:
        assert all(0 <= v <= 100 for v in option["scores"].values())
        assert abs(sum(option["weighted_contributions"].values()) - option["total_score"]) < 0.02
        expected = sum(option["scores"][k] * DEFAULT[k] for k in DEFAULT)
        assert abs(option["total_score"] - expected) < 0.02
    scores = [o["total_score"] for o in report["options"]]
    assert scores == sorted(scores, reverse=True)
    assert report["recommended_option"] == report["options"][0]["option_id"]
    assert report["winning_reasons"] and "scored" in report["winning_reasons"][0]


def test_scenario_one_recommends_on_time_hybrid_with_exact_costs(seeded):
    report = decide(seeded, "SCENARIO_1")
    options = by_id(report)
    assert report["recommended_option"] == "HYBRID_TRANSFER_SUPPLIER_SUP-003"
    hybrid = options["HYBRID_TRANSFER_SUPPLIER_SUP-003"]
    assert hybrid["cost_breakdown"] == {"procurement": 230400.0, "transfer": 1800.0, "sla_penalty": 0.0, "total": 232200.0}
    assert hybrid["late_days"] == 0 and hybrid["plan"]["transfers"][0]["quantity"] == 100
    slower = options["HYBRID_TRANSFER_SUPPLIER_SUP-002"]
    assert slower["late_days"] == 1 and slower["cost_breakdown"]["sla_penalty"] == 4500.0
    assert db_approval(seeded, report)["selected_option"] == report["recommended_option"]


def db_approval(db, report):
    return {"selected_option": db.get(ApprovalRequest, report["approval_id"]).selected_option}


def test_strategies_are_generated_only_when_feasible(seeded):
    report = decide(seeded, "SCENARIO_1")
    ids = set(by_id(report))
    assert "SPLIT_SHIPMENT_SUP-002" in ids          # SUP-002 lead time misses the due date
    assert "SPLIT_SHIPMENT_SUP-003" not in ids      # SUP-003 is on time, so no split is needed
    assert {"WAIT_PRIMARY", "SUPPLIER_SUP-002", "SUPPLIER_SUP-003"} <= ids
    split = by_id(report)["SPLIT_SHIPMENT_SUP-002"]
    assert split["on_time_fraction"] == 0.8 and split["cost_breakdown"]["sla_penalty"] == 900.0


def test_scenario_two_builds_one_consolidated_plan_for_all_orders(seeded):
    report = decide(seeded, "SCENARIO_2")
    assert report["group_id"] == "GRP-01" and report["member_incident_ids"] == ["INC-1002", "INC-1003", "INC-1004"]
    assert report["recommended_option"] == "SUPPLIER_SUP-002"
    assert by_id(report)["SUPPLIER_SUP-002"]["plan"]["procurement"]["quantity"] == 200
    assert seeded.query(ApprovalRequest).count() == 1
    assert {i.status for i in seeded.query(Incident)} == {"AWAITING_APPROVAL"}


def test_scenario_three_proves_expedite_versus_penalty_mathematically(seeded):
    report = decide(seeded, "SCENARIO_3")
    proof = report["expedite_vs_penalty"]
    assert proof["expedite_total_cost"] == 105125.0 and proof["wait_total_cost"] == 10500.0
    assert proof["late_days_if_waiting"] == 3 and proof["sla_penalty_per_day"] == 3500
    assert proof["cheaper_option_id"] == "WAIT_PRIMARY" and proof["breakeven_delay_days"] == 30.0
    assert "absorbing the penalty is cheaper by $94,625" in proof["verdict"]
    assert report["cost_warning"] and "$94,625" in report["cost_warning"]


def test_scenario_four_is_pure_warehouse_transfer(seeded):
    report = decide(seeded, "SCENARIO_4")
    assert [o["option_id"] for o in report["options"]] == ["INTER_WAREHOUSE_TRANSFER"]
    option = report["options"][0]
    assert option["cost"] == 1440.0 and option["plan"]["procurement"] is None
    assert option["plan"]["transfers"][0]["source"] == "WH-003"
    assert {s["strategy"] for s in report["strategies_not_generated"]} == set()


def test_scenario_five_escalates_because_nothing_is_feasible(seeded):
    report = decide(seeded, "SCENARIO_5")
    assert report["escalation_required"] and report["options"] == [] and report["approval_id"] is None
    reasons = " ".join(s["reason"] for s in report["strategies_not_generated"])
    assert "capacity" in reasons and "No open purchase order" in reasons
    assert seeded.get(Incident, "INC-1045").status == "ESCALATED"


def test_rejected_option_is_excluded_from_the_next_decision(seeded):
    first = decide(seeded, "SCENARIO_1")
    approve_pending(seeded, first["approval_id"], "REJECTED", "too expensive")
    second = make_decision(seeded, "INC-1001")
    assert second["recommended_option"] != first["recommended_option"]
    assert first["recommended_option"] not in by_id(second)
    assert second["excluded_options"][0]["option_id"] == first["recommended_option"]


def test_rejecting_every_option_escalates(seeded):
    report = decide(seeded, "SCENARIO_4")
    approve_pending(seeded, report["approval_id"], "REJECTED", "no")
    again = make_decision(seeded, "INC-1044")
    assert again["escalation_required"] and again["escalation_reason"] == "All feasible options were rejected"


def test_what_if_uses_catalog_terms_and_validates_inputs(seeded):
    result = compare_scenarios(seeded, "PROD-108", 50, "SUP-004", delay_days=1, sla_penalty_per_day=3500)
    assert result["supplier_cost"] == 105125 and result["sla_penalty_exposure"] == 3500
    assert result["expedite_beats_penalty"] is False
    mixed = compare_scenarios(seeded, "PROD-101", 100, "SUP-003", warehouse_transfer_quantity=40)
    assert (mixed["transfer_cost"], mixed["supplier_quantity"], mixed["supplier_cost"]) == (720.0, 60, 138240.0)
    with pytest.raises(NotFoundError):
        compare_scenarios(seeded, "PROD-999", 1)
    with pytest.raises(ValidationFailedError):
        compare_scenarios(seeded, "PROD-108", 1, "SUP-002")  # SUP-002 does not supply PROD-108


def test_every_weight_rule_is_seeded(seeded):
    ids = {r.id for r in seeded.query(BusinessRule)}
    assert set(WEIGHT_KEYS.values()) <= ids and set(default_rule_values()) <= ids

import pytest

from app.data.seed_data import SCENARIOS, trigger_scenario
from app.models.domain_models import ApprovalRequest, AuditLog, Incident, PurchaseOrder

HAPPY_PATH = ["SCENARIO_TRIGGERED", "INCIDENT_SCAN", "EVIDENCE_BUILT", "OPTIONS_SCORED", "APPROVAL_DECIDED",
              "ACTION_EXECUTED", "DRAFTS_CREATED", "LESSONS_RECORDED"]
EXPECTED = {  # scenario -> (first incident, recommended strategy, final incident status, rescue PO quantity)
    "SCENARIO_1": ("INC-1001", "HYBRID_TRANSFER_SUPPLIER_SUP-003", 100),
    "SCENARIO_2": ("INC-1002", "SUPPLIER_SUP-002", 200),
    "SCENARIO_3": ("INC-1043", "SUPPLIER_SUP-004", 50),
    "SCENARIO_4": ("INC-1044", "INTER_WAREHOUSE_TRANSFER", None),
}


def is_subsequence(expected, actual):
    iterator = iter(actual)
    return all(item in iterator for item in expected)


@pytest.mark.parametrize("scenario_id", list(EXPECTED))
def test_lifecycle_scan_investigate_group_decide_pause_approve_execute_communicate_learn(seeded, workflow, scenario_id):
    incident_id, recommended, po_quantity = EXPECTED[scenario_id]
    trigger_scenario(seeded, scenario_id)

    started = workflow.start(incident_id)
    assert started["paused_for_approval"] and started["status"] == "AWAITING_APPROVAL"   # paused at the HITL gate
    assert started["decision"]["recommended_option"] == recommended
    assert seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").count() == 0        # nothing executed yet
    seeded.expire_all()
    assert seeded.get(Incident, incident_id).status == "AWAITING_APPROVAL"

    done = workflow.decide(started["approval_id"], "APPROVED", "approved in test")
    assert done["status"] == "COMPLETE" and done["execution"]["status"] == "EXECUTED"
    assert len(done["communications"]) == 4 and done["learning"]["recommendations"]

    seeded.expire_all()
    members = SCENARIOS[scenario_id]["incident_ids"]
    for member in members:
        row = seeded.get(Incident, member)
        assert row.status == "EXECUTED" and row.investigation and row.decision and row.execution
        assert row.communications and row.learning and row.resolved_at
    rescue = seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").all()
    assert [p.quantity for p in rescue] == ([po_quantity] if po_quantity else [])
    if scenario_id == "SCENARIO_2":
        assert {seeded.get(Incident, m).group_id for m in members} == {"GRP-01"}

    actions = [a.action for a in seeded.query(AuditLog).order_by(AuditLog.id)]
    assert is_subsequence(HAPPY_PATH if scenario_id != "SCENARIO_2" else HAPPY_PATH[:1] + ["INCIDENTS_GROUPED"] + HAPPY_PATH[1:], actions)
    agents = {a.agent for a in seeded.query(AuditLog)}
    assert {"monitoring", "investigation", "decision", "human_approval", "execution", "communication", "learning"} <= agents
    approval = seeded.get(ApprovalRequest, started["approval_id"])
    assert approval.status == "APPROVED" and approval.workflow_thread_id == f"rescue-{members[0]}"


def test_scenario_five_unresolvable_stockout_escalates_with_executive_and_customer_drafts(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_5")
    result = workflow.start("INC-1045")
    assert result["status"] == "ESCALATED" and result["decision"]["escalation_required"]
    incident = seeded.get(Incident, "INC-1045")
    drafts = {d["audience"]: d for d in incident.communications}
    assert set(drafts) == {"customer", "supplier", "warehouse_operations", "executive_leadership"}
    assert "SLA service credit" in drafts["customer"]["body"] and "$8,000 per day" in drafts["customer"]["body"]
    assert "ESCALATED" in drafts["executive_leadership"]["body"]
    actions = [a.action for a in seeded.query(AuditLog).order_by(AuditLog.id)]
    assert is_subsequence(["OPTIONS_SCORED", "INCIDENT_ESCALATED", "DRAFTS_CREATED", "LESSONS_RECORDED"], actions)
    assert "ACTION_EXECUTED" not in actions


def test_every_scenario_can_run_in_one_database_without_interference(seeded, workflow):
    for scenario_id in SCENARIOS:
        trigger_scenario(seeded, scenario_id)
    results = {inc: workflow.start(inc) for inc in ("INC-1001", "INC-1002", "INC-1043", "INC-1044", "INC-1045")}
    assert [r["status"] for r in results.values()] == ["AWAITING_APPROVAL"] * 4 + ["ESCALATED"]
    assert seeded.query(ApprovalRequest).count() == 4
    assert results["INC-1002"]["group_id"] == "GRP-01" and results["INC-1001"]["group_id"] is None

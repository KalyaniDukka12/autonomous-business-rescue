import pytest

from app.agents import execution_agent
from app.data.seed_data import trigger_scenario
from app.errors import ConflictError, NotFoundError
from app.models.domain_models import (
    ApprovalRequest, AuditLog, ExecutionRun, Incident, Inventory, PurchaseOrder,
)


def count_actions(db, action):
    db.expire_all()
    return db.query(AuditLog).filter_by(action=action).count()


def test_workflow_pauses_persists_and_resumes_after_restart(seeded, make_workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    first = make_workflow()
    started = first.start("INC-1001")
    assert started["paused_for_approval"] and started["status"] == "AWAITING_APPROVAL"
    approval_id = started["approval_id"]
    first.close()  # simulate the application stopping

    restarted = make_workflow()  # brand-new graph and checkpointer on the same files
    status = restarted.status("INC-1001")
    assert status["paused_for_approval"] and status["pending_approval_id"] == approval_id
    assert status["thread_id"] == "rescue-INC-1001" and status["next_nodes"] == ["human_approval_gate"]

    result = restarted.decide(approval_id, "APPROVED", "go")
    assert result["status"] == "COMPLETE" and result["execution"]["status"] == "EXECUTED"
    assert seeded.get(Incident, "INC-1001").status == "EXECUTED"
    # the same workflow resumed: earlier agents did not run again
    for action in ("EVIDENCE_BUILT", "OPTIONS_SCORED", "ACTION_EXECUTED", "DRAFTS_CREATED", "LESSONS_RECORDED"):
        assert count_actions(seeded, action) == 1
    timeline = [t["agent"] for t in restarted.status("INC-1001")["timeline"]]
    assert timeline.count("monitoring") == 1 and timeline.count("investigation") == 1
    assert timeline[-3:] == ["execution", "communication", "learning"]


def test_starting_an_existing_workflow_does_not_create_a_duplicate(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    first = workflow.start("INC-1001")
    second = workflow.start("INC-1001")
    assert second["resumed_existing"] is True and second["approval_id"] == first["approval_id"]
    assert seeded.query(ApprovalRequest).count() == 1
    assert count_actions(seeded, "EVIDENCE_BUILT") == 1 and count_actions(seeded, "OPTIONS_SCORED") == 1


def test_finished_workflow_is_not_rerun(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_4")
    started = workflow.start("INC-1044")
    workflow.decide(started["approval_id"], "APPROVED")
    again = workflow.start("INC-1044")
    assert again["resumed_existing"] is True and again["status"] == "COMPLETE" and not again["paused_for_approval"]
    assert seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").count() == 0
    assert seeded.query(ExecutionRun).count() == 1


def test_rejection_reevaluates_then_escalates_after_second_rejection(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    first = workflow.start("INC-1001")
    outcome1 = workflow.decide(first["approval_id"], "REJECTED", "too expensive")
    assert outcome1["status"] == "AWAITING_APPROVAL" and outcome1["next_approval_id"]
    assert outcome1["next_approval_id"] != first["approval_id"]
    second_option = seeded.get(ApprovalRequest, outcome1["next_approval_id"]).selected_option
    assert second_option != first["decision"]["recommended_option"]

    outcome2 = workflow.decide(outcome1["next_approval_id"], "REJECTED", "still too expensive")
    assert outcome2["status"] == "ESCALATED" and outcome2["next_approval_id"] is None
    assert seeded.get(Incident, "INC-1001").status == "ESCALATED"
    assert outcome2["communications"] and outcome2["learning"]["recorded"]["strategy"] == "ESCALATED"
    assert seeded.query(ExecutionRun).count() == 0 and seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").count() == 0

    history = workflow.status("INC-1001")["approval_history"]
    assert [(h["status"], h["reviewer_notes"]) for h in history] == [("REJECTED", "too expensive"), ("REJECTED", "still too expensive")]


def test_approval_history_is_kept_across_rejection_then_approval(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    first = workflow.start("INC-1001")
    nxt = workflow.decide(first["approval_id"], "REJECTED", "try another")["next_approval_id"]
    done = workflow.decide(nxt, "APPROVED", "fine")
    assert done["status"] == "COMPLETE"
    assert [h["status"] for h in workflow.status("INC-1001")["approval_history"]] == ["REJECTED", "APPROVED"]


def test_repeated_or_unknown_approval_decisions_are_refused(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    started = workflow.start("INC-1001")
    workflow.decide(started["approval_id"], "APPROVED")
    with pytest.raises(ConflictError, match="already decided"):
        workflow.decide(started["approval_id"], "APPROVED")
    with pytest.raises(NotFoundError):
        workflow.decide("APR-NOPE", "APPROVED")
    assert seeded.query(ExecutionRun).count() == 1
    seeded.expire_all()
    assert seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").count() == 1


def test_expired_workflow_reference_is_handled_gracefully_and_can_be_restarted(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    started = workflow.start("INC-1001")
    assert workflow.purge_all_threads() == 1  # e.g. the checkpoint store was cleared
    with pytest.raises(ConflictError) as excinfo:
        workflow.decide(started["approval_id"], "APPROVED")
    assert excinfo.value.details["code"] == "workflow_unavailable" and "restart=true" in excinfo.value.message
    assert seeded.get(ApprovalRequest, started["approval_id"]).status == "PENDING"  # nothing was consumed

    restarted = workflow.start("INC-1001", restart=True)
    assert restarted["resumed_existing"] is False and restarted["approval_id"] != started["approval_id"]
    seeded.expire_all()
    assert seeded.get(ApprovalRequest, started["approval_id"]).status == "SUPERSEDED"
    assert workflow.decide(restarted["approval_id"], "APPROVED")["status"] == "COMPLETE"


def test_status_of_unstarted_workflow_and_unknown_incident(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_4")
    status = workflow.status("INC-1044")
    assert status["exists"] is False and status["status"] == "NOT_STARTED" and status["approval_history"] == []
    with pytest.raises(NotFoundError):
        workflow.start("INC-9999")


def test_group_members_share_one_workflow_and_one_approval(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_2")
    via_member = workflow.start("INC-1003")
    assert via_member["plan_owner_incident_id"] == "INC-1002" and via_member["group_id"] == "GRP-01"
    via_lead = workflow.start("INC-1002")
    assert via_lead["resumed_existing"] and via_lead["approval_id"] == via_member["approval_id"]
    assert seeded.query(ApprovalRequest).count() == 1
    done = workflow.decide(via_member["approval_id"], "APPROVED")
    assert done["status"] == "COMPLETE"
    seeded.expire_all()
    assert {i.status for i in seeded.query(Incident)} == {"EXECUTED"}
    assert seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").count() == 1


def test_unresolvable_incident_escalates_without_waiting_for_approval(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_5")
    result = workflow.start("INC-1045")
    assert result["status"] == "ESCALATED" and not result["paused_for_approval"] and result["approval_id"] is None
    incident = seeded.get(Incident, "INC-1045")
    assert incident.status == "ESCALATED" and incident.communications
    customer = next(d for d in incident.communications if d["audience"] == "customer")
    assert "SLA service credit" in customer["body"]
    assert seeded.query(ApprovalRequest).count() == 0 and seeded.query(ExecutionRun).count() == 0


def test_failed_execution_rolls_back_and_escalates_through_the_workflow(seeded, workflow, monkeypatch):
    trigger_scenario(seeded, "SCENARIO_1")
    started = workflow.start("INC-1001")
    monkeypatch.setattr(execution_agent, "_create_rescue_purchase_order",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ERP offline")))
    result = workflow.decide(started["approval_id"], "APPROVED")
    assert result["status"] == "ESCALATED" and result["execution"]["status"] == "FAILED"
    seeded.expire_all()
    assert {r.warehouse_id: (r.quantity, r.reserved_quantity) for r in
            seeded.query(Inventory).filter_by(product_id="PROD-101")} == {"WH-001": (300, 0), "WH-002": (100, 0), "WH-003": (0, 0)}
    assert seeded.query(PurchaseOrder).filter_by(purpose="RESCUE").count() == 0
    assert count_actions(seeded, "EXECUTION_FAILED") == 1

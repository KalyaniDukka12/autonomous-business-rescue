"""LangGraph topology.

START -> monitoring -> cross_incident -> investigation -> decision
decision -> [escalation_node]                       when no feasible option exists
decision -> (pause) human_approval_gate             otherwise
gate: APPROVED -> execution -> communication -> learning -> END
      REJECTED (< 2) -> decision (re-evaluates, excluding rejected options)
      REJECTED (>= 2) -> escalation -> communication -> learning -> END
      still PENDING -> pause again
execution failure -> escalation

Nodes open their own database sessions so the compiled graph can be checkpointed to SQLite
and resumed by a different process after a restart."""
from collections.abc import Callable
from typing import Literal

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session, sessionmaker

from app.agents.communication_agent import draft_communications
from app.agents.decision_agent import make_decision
from app.agents.execution_agent import execute_approved_action
from app.agents.investigation_agent import investigate
from app.agents.learning_agent import learn_from_incident
from app.agents.monitoring_agent import scan_incidents
from app.agents.tools import audit
from app.models.domain_models import ApprovalRequest, Incident
from app.orchestration.state import RescueWorkflowState
from app.services.narrative_service import NarrativeService
from app.simulation.cross_incident import group_related_incidents
from app.utils import utcnow

MAX_REJECTIONS = 2


def thread_id_for(incident_id: str) -> str:
    return f"rescue-{incident_id}"


def build_workflow(session_factory: sessionmaker[Session], checkpointer, narrative: NarrativeService | None = None):
    narrative = narrative or NarrativeService()

    def mark(state: RescueWorkflowState, agent: str, status: str) -> list[dict]:
        return state.get("agent_timeline", []) + [{"agent": agent, "status": status, "at": utcnow().isoformat()}]

    def monitoring_node(state: RescueWorkflowState):
        with session_factory() as db:
            scan_incidents(db)
            incident = db.get(Incident, state["incident_id"])
            if incident is None:
                raise ValueError(f"Incident not found: {state['incident_id']}")
            data = {"id": incident.id, "order_id": incident.order_id, "status": incident.status,
                    "group_id": incident.group_id, "priority_score": incident.priority_score}
        return {"incident_data": data, "agent_timeline": mark(state, "monitoring", "complete"), "status": "MONITORED"}

    def cross_incident_node(state: RescueWorkflowState):
        with session_factory() as db:
            group = group_related_incidents(db, state["incident_id"])
        return {"cross_incident_group": group, "agent_timeline": mark(state, "cross_incident", "complete")}

    def investigation_node(state: RescueWorkflowState):
        with session_factory() as db:
            report = investigate(db, state["incident_id"], narrative)
        return {"investigation_report": report.model_dump(mode="json"),
                "agent_timeline": mark(state, "investigation", "complete")}

    def decision_node(state: RescueWorkflowState, config):
        thread_id = config["configurable"]["thread_id"]
        with session_factory() as db:
            report = make_decision(db, state["incident_id"], narrative, thread_id)
        escalated = report["escalation_required"]
        return {"decision_report": report, "approval_id": report["approval_id"], "approval_status": "PENDING",
                "agent_timeline": mark(state, "decision", "escalated" if escalated else "complete"),
                "status": "ESCALATED" if escalated else "AWAITING_APPROVAL"}

    def route_after_decision(state: RescueWorkflowState) -> Literal["human_approval_gate", "escalation_node"]:
        return "escalation_node" if state["decision_report"]["escalation_required"] else "human_approval_gate"

    def human_approval_gate(state: RescueWorkflowState):
        """Runs only after a human decision is recorded in the database (the source of truth)."""
        with session_factory() as db:
            approval = db.get(ApprovalRequest, state["approval_id"])
            rejections = db.query(ApprovalRequest).filter(
                ApprovalRequest.incident_id == approval.incident_id, ApprovalRequest.status == "REJECTED").count()
            update = {"approval_status": approval.status, "rejection_count": rejections,
                      "rejection_notes": approval.reviewer_notes or "" if approval.status == "REJECTED" else ""}
        return {**update, "agent_timeline": mark(state, "human_approval_gate", update["approval_status"].lower())}

    def route_after_gate(state: RescueWorkflowState) -> Literal[
            "execution_node", "decision_node", "escalation_node", "human_approval_gate"]:
        status = state.get("approval_status")
        if status == "APPROVED":
            return "execution_node"
        if status == "REJECTED":
            return "escalation_node" if state.get("rejection_count", 0) >= MAX_REJECTIONS else "decision_node"
        return "human_approval_gate"

    def execution_node(state: RescueWorkflowState):
        with session_factory() as db:
            result = execute_approved_action(db, state["approval_id"])
        failed = result.get("status") == "FAILED"
        return {"execution_report": result, "status": "EXECUTION_FAILED" if failed else "EXECUTED",
                "agent_timeline": mark(state, "execution", "failed" if failed else "complete")}

    def route_after_execution(state: RescueWorkflowState) -> Literal["communication_node", "escalation_node"]:
        return "escalation_node" if state["execution_report"].get("status") == "FAILED" else "communication_node"

    def escalation_node(state: RescueWorkflowState):
        with session_factory() as db:
            incident = db.get(Incident, state["incident_id"])
            members = (db.query(Incident).filter(Incident.group_id == incident.group_id).all()
                       if incident.group_id else [incident])
            for member in members:
                member.status, member.escalation_required = "ESCALATED", True
            db.commit()
            audit(db, "orchestrator", "INCIDENT_ESCALATED",
                  {"rejections": state.get("rejection_count", 0), "reason": state.get("status")}, incident.id)
        return {"status": "ESCALATED", "agent_timeline": mark(state, "escalation", "complete")}

    def communication_node(state: RescueWorkflowState):
        with session_factory() as db:
            drafts = draft_communications(db, state["incident_id"], narrative)
        return {"communications": drafts, "agent_timeline": mark(state, "communication", "complete")}

    def learning_node(state: RescueWorkflowState):
        with session_factory() as db:
            report = learn_from_incident(db, state["incident_id"], narrative)
        final = "ESCALATED" if state.get("status") == "ESCALATED" else "COMPLETE"
        return {"learning_report": report, "agent_timeline": mark(state, "learning", "complete"), "status": final}

    graph = StateGraph(RescueWorkflowState)
    nodes: dict[str, Callable] = {
        "monitoring_node": monitoring_node, "cross_incident_node": cross_incident_node,
        "investigation_node": investigation_node, "decision_node": decision_node,
        "human_approval_gate": human_approval_gate, "execution_node": execution_node,
        "escalation_node": escalation_node, "communication_node": communication_node,
        "learning_node": learning_node,
    }
    for name, node in nodes.items():
        graph.add_node(name, node)
    graph.add_edge(START, "monitoring_node")
    graph.add_edge("monitoring_node", "cross_incident_node")
    graph.add_edge("cross_incident_node", "investigation_node")
    graph.add_edge("investigation_node", "decision_node")
    graph.add_conditional_edges("decision_node", route_after_decision)
    graph.add_conditional_edges("human_approval_gate", route_after_gate)
    graph.add_conditional_edges("execution_node", route_after_execution)
    graph.add_edge("escalation_node", "communication_node")
    graph.add_edge("communication_node", "learning_node")
    graph.add_edge("learning_node", END)
    return graph.compile(checkpointer=checkpointer, interrupt_before=["human_approval_gate"])

"""Application-facing control of the persistent LangGraph workflow."""
import logging
import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy.orm import Session, sessionmaker

from app.agents.tools import audit
from app.errors import ConflictError, NotFoundError
from app.models.domain_models import ApprovalRequest, Incident, IncidentGroup
from app.orchestration.workflow import build_workflow, thread_id_for
from app.services.narrative_service import NarrativeService
from app.simulation.cross_incident import group_open_incidents
from app.utils import utcnow

logger = logging.getLogger(__name__)
GATE = "human_approval_gate"


def open_checkpointer(path: str) -> SqliteSaver:
    if path != ":memory:":
        Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    saver = SqliteSaver(sqlite3.connect(path, check_same_thread=False))
    saver.setup()  # create the tables now; they are otherwise created lazily on the first checkpoint
    return saver


class WorkflowService:
    def __init__(self, session_factory: sessionmaker[Session], checkpointer: SqliteSaver,
                 narrative: NarrativeService | None = None) -> None:
        self.session_factory = session_factory
        self.checkpointer = checkpointer
        self.graph = build_workflow(session_factory, checkpointer, narrative or NarrativeService())

    # -- helpers ---------------------------------------------------------------
    @staticmethod
    def _config(owner_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id_for(owner_id)}}

    def _owner(self, db: Session, incident_id: str) -> tuple[Incident, str, str | None]:
        incident = db.get(Incident, incident_id)
        if incident is None:
            raise NotFoundError(f"Incident not found: {incident_id}")
        group_open_incidents(db)
        db.refresh(incident)
        group = db.get(IncidentGroup, incident.group_id) if incident.group_id else None
        return incident, (group.lead_incident_id if group and group.lead_incident_id else incident.id), incident.group_id

    def _snapshot(self, owner_id: str):
        return self.graph.get_state(self._config(owner_id))

    @staticmethod
    def _paused(snapshot) -> bool:
        return bool(snapshot.next) and GATE in snapshot.next

    def _describe(self, snapshot, incident_id: str, owner_id: str, group_id: str | None, resumed: bool) -> dict:
        values = snapshot.values or {}
        paused = self._paused(snapshot)
        return {"incident_id": incident_id, "status": values.get("status", "UNKNOWN"),
                "approval_id": values.get("approval_id"),
                "decision": values.get("decision_report"), "plan_owner_incident_id": owner_id,
                "group_id": group_id, "resumed_existing": resumed, "paused_for_approval": paused}

    # -- operations ------------------------------------------------------------
    def start(self, incident_id: str, restart: bool = False) -> dict:
        """Start the workflow, or return the existing one (paused or finished) without re-running it."""
        with self.session_factory() as db:
            incident, owner_id, group_id = self._owner(db, incident_id)
            if restart:
                self._discard_workflow(db, owner_id)
            snapshot = self._snapshot(owner_id)
            if snapshot.values:
                logger.info("Workflow for %s already exists (next=%s); not restarting", owner_id, snapshot.next)
                return self._describe(snapshot, incident_id, owner_id, group_id, resumed=True)
            thread_id = thread_id_for(owner_id)
            owner = db.get(Incident, owner_id)
            owner.workflow_thread_id = thread_id
            db.commit()
        result = self.graph.invoke({"incident_id": owner_id, "agent_timeline": [], "rejection_count": 0},
                                   config=self._config(owner_id))
        snapshot = self._snapshot(owner_id)
        out = self._describe(snapshot, incident_id, owner_id, group_id, resumed=False)
        out["status"] = result.get("status", out["status"])
        return out

    def decide(self, approval_id: str, decision: str, notes: str = "") -> dict:
        with self.session_factory() as db:
            approval = db.get(ApprovalRequest, approval_id)
            if approval is None:
                raise NotFoundError(f"Approval not found: {approval_id}")
            if approval.status != "PENDING":
                raise ConflictError(f"Approval {approval_id} was already decided ({approval.status})")
            owner_id = approval.incident_id
            snapshot = self._snapshot(owner_id)
            if not snapshot.values or not self._paused(snapshot) or snapshot.values.get("approval_id") != approval_id:
                raise ConflictError(
                    "The workflow for this approval is not waiting at the approval gate (it may have expired or been "
                    "replaced). Restart it with POST /api/v1/incidents/{id}/run?restart=true.",
                    details={"code": "workflow_unavailable"})
            claimed = (db.query(ApprovalRequest)
                       .filter(ApprovalRequest.id == approval_id, ApprovalRequest.status == "PENDING")
                       .update({"status": decision, "reviewer_notes": notes, "decided_at": utcnow()}))
            if not claimed:
                db.rollback()
                raise ConflictError(f"Approval {approval_id} was already decided")
            if decision == "REJECTED":
                approval.rejection_count = (db.query(ApprovalRequest).filter(
                    ApprovalRequest.incident_id == owner_id, ApprovalRequest.status == "REJECTED").count())
            db.commit()
            audit(db, "human_approval", "APPROVAL_DECIDED",
                  {"approval_id": approval_id, "decision": decision, "reviewer_notes": notes,
                   "option": approval.selected_option}, owner_id)
        result = self.graph.invoke(None, config=self._config(owner_id))
        snapshot = self._snapshot(owner_id)
        next_approval = result.get("approval_id") if self._paused(snapshot) and result.get("approval_id") != approval_id else None
        return {"approval_id": approval_id, "decision": decision, "incident_id": owner_id,
                "status": result.get("status"), "next_approval_id": next_approval,
                "execution": result.get("execution_report"), "communications": result.get("communications"),
                "learning": result.get("learning_report")}

    def status(self, incident_id: str) -> dict:
        with self.session_factory() as db:
            incident, owner_id, group_id = self._owner(db, incident_id)
            approvals = (db.query(ApprovalRequest).filter(ApprovalRequest.incident_id == owner_id)
                         .order_by(ApprovalRequest.created_at).all())
            history = [{"approval_id": a.id, "option": a.selected_option, "status": a.status,
                        "reviewer_notes": a.reviewer_notes, "created_at": a.created_at.isoformat(),
                        "decided_at": a.decided_at.isoformat() if a.decided_at else None} for a in approvals]
        snapshot = self._snapshot(owner_id)
        values = snapshot.values or {}
        return {"incident_id": incident_id, "plan_owner_incident_id": owner_id, "group_id": group_id,
                "thread_id": thread_id_for(owner_id), "exists": bool(values),
                "paused_for_approval": self._paused(snapshot), "next_nodes": list(snapshot.next),
                "status": values.get("status", "NOT_STARTED"), "pending_approval_id":
                values.get("approval_id") if self._paused(snapshot) else None,
                "rejection_count": values.get("rejection_count", 0), "timeline": values.get("agent_timeline", []),
                "approval_history": history}

    # -- maintenance -------------------------------------------------------------
    def _discard_workflow(self, db: Session, owner_id: str) -> None:
        db.query(ApprovalRequest).filter(ApprovalRequest.incident_id == owner_id,
                                         ApprovalRequest.status == "PENDING").update({"status": "SUPERSEDED"})
        db.commit()
        self.checkpointer.delete_thread(thread_id_for(owner_id))
        audit(db, "orchestrator", "WORKFLOW_RESTARTED", {"thread_id": thread_id_for(owner_id)}, owner_id)

    def purge_all_threads(self) -> int:
        """Drop every checkpoint (used when the demo data is reset)."""
        with self.checkpointer.lock:
            rows = self.checkpointer.conn.execute("SELECT DISTINCT thread_id FROM checkpoints").fetchall()
        for (thread_id,) in rows:
            self.checkpointer.delete_thread(thread_id)
        return len(rows)

    def close(self) -> None:
        self.checkpointer.conn.close()

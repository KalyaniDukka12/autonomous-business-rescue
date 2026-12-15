from typing import Any, TypedDict


class RescueWorkflowState(TypedDict, total=False):
    incident_id: str
    incident_data: dict[str, Any]
    cross_incident_group: dict[str, Any]
    investigation_report: dict[str, Any]
    decision_report: dict[str, Any]
    approval_id: str | None
    approval_status: str
    rejection_notes: str
    rejection_count: int
    execution_report: dict[str, Any]
    communications: list[dict[str, Any]]
    learning_report: dict[str, Any]
    agent_timeline: list[dict[str, Any]]
    status: str

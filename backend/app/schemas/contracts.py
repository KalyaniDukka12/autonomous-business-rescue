from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Contract(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ----- agent outputs -------------------------------------------------------
class EvidenceRecord(Contract):
    source_type: str
    record_id: str
    finding: str


class MonitoringOutput(Contract):
    incidents: list[dict] = Field(default_factory=list)
    supplier_anomalies: list[dict] = Field(default_factory=list)
    priority_score: float = Field(ge=0, le=100)
    scanned_at: datetime


class RootCauseNarrative(Contract):
    summary: str = Field(min_length=1)
    contributing_factors: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)


class InvestigationOutput(Contract):
    incident_id: str
    confirmed_facts: list[str]
    inferred_conclusions: list[str]
    missing_information: list[str]
    unverified_assumptions: list[str]
    evidence: list[EvidenceRecord]
    confidence: float = Field(ge=0, le=1)
    shortage_quantity: int = Field(ge=0)
    shortage_assessment: dict = Field(default_factory=dict)
    inventory_snapshot: dict = Field(default_factory=dict)
    root_cause_narrative: RootCauseNarrative | None = None
    narrative_source: str = "deterministic"


class DecisionOption(Contract):
    option_id: str
    strategy: str
    title: str
    description: str
    cost: float = Field(ge=0)
    delivery_days: float = Field(ge=0)
    feasible: bool
    scores: dict[str, float]
    total_score: float


class TradeoffNarrative(Contract):
    summary: str = Field(min_length=1)
    option_notes: dict[str, str] = Field(default_factory=dict)
    recommendation_rationale: str = Field(min_length=1)


class DecisionOutput(Contract):
    incident_id: str
    options: list[dict]
    recommended_option: str | None
    approval_id: str | None
    escalation_required: bool = False


class DraftMessage(Contract):
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)


class PreventionNarrative(Contract):
    recommendations: list[str] = Field(default_factory=list)


# ----- API requests / responses -------------------------------------------
class ApprovalDecision(Contract):
    decision: Literal["APPROVED", "REJECTED"]
    reviewer_notes: str = Field(default="", max_length=2000)


class RejectionRequest(Contract):
    reason: str = Field(min_length=3, max_length=2000)


class ApprovalNote(Contract):
    reviewer_notes: str = Field(default="", max_length=2000)


class WhatIfRequest(Contract):
    product_id: str
    shortage_quantity: int = Field(ge=0)
    supplier_id: str | None = None
    warehouse_transfer_quantity: int = Field(default=0, ge=0)
    delay_days: int = Field(default=0, ge=0)
    split_quantity: int = Field(default=0, ge=0)
    sla_penalty_per_day: float = Field(default=0, ge=0)


class IncidentRunOutput(Contract):
    incident_id: str
    status: str
    approval_id: str | None = None
    decision: dict | None = None
    plan_owner_incident_id: str | None = None
    group_id: str | None = None
    resumed_existing: bool = False
    paused_for_approval: bool = False


class DecisionWeights(Contract):
    cost_efficiency: float = Field(ge=0, le=1)
    delivery_feasibility: float = Field(ge=0, le=1)
    supplier_reliability: float = Field(ge=0, le=1)
    customer_impact: float = Field(ge=0, le=1)
    operational_risk: float = Field(ge=0, le=1)


class DraftEdit(Contract):
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=5000)
    reviewed: bool = False

    @field_validator("subject", "body")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

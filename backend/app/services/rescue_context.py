"""Everything the agents need to reason about one rescue: the incident (or its group), the
affected orders, and ONE inventory snapshot reused for monitoring, investigation, decision
and execution validation."""
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.domain_models import CustomerOrder, Incident, IncidentGroup, OrderItem, Product, Supplier
from app.services.inventory_service import (
    DemandMember, InventorySnapshot, ShortageAssessment, assess_demand,
)
from app.services.rules_service import RuleSet, load_rules


@dataclass
class RescueContext:
    incident: Incident
    lead_order: CustomerOrder
    product: Product
    destination: str
    group: IncidentGroup | None
    incidents: list[Incident]
    members: list[DemandMember]
    assessment: ShortageAssessment
    rules: RuleSet = field(repr=False)
    supplier_reliability: dict[str, float] = field(default_factory=dict, repr=False)

    @property
    def order_ids(self) -> list[str]:
        return [m.order_id for m in self.members]

    @property
    def total_penalty_per_day(self) -> float:
        return sum(m.sla_penalty_per_day for m in self.members)

    @property
    def earliest_due(self):
        return min(m.due for m in self.members)

    @property
    def requirement(self) -> int:
        return self.assessment.requirement


def build_context(db: Session, incident_id: str, snapshot: InventorySnapshot | None = None,
                  rules: RuleSet | None = None) -> RescueContext:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise ValueError(f"Incident not found: {incident_id}")
    if incident.order_id is None:
        raise ValueError(f"Incident {incident_id} has no customer order")
    group = db.get(IncidentGroup, incident.group_id) if incident.group_id else None
    incidents = (db.query(Incident).filter(Incident.group_id == group.id).order_by(Incident.id).all()
                 if group else [incident])
    lead_incident = db.get(Incident, group.lead_incident_id) if group and group.lead_incident_id else incident
    lead_order = db.get(CustomerOrder, lead_incident.order_id)
    product_id = incident.product_id
    if product_id is None:
        item = db.query(OrderItem).filter(OrderItem.order_id == incident.order_id).first()
        product_id = item.product_id if item else None
    product = db.get(Product, product_id) if product_id else None
    if lead_order is None or product is None:
        raise ValueError(f"Incident {incident_id} lacks the order/product records required for a rescue")
    destination = lead_order.fulfillment_warehouse_id
    if destination is None:
        raise ValueError(f"Order {lead_order.id} has no fulfillment warehouse")
    rules = rules or load_rules(db)
    assessment, members = assess_demand(db, product.id, destination, [i.order_id for i in incidents],
                                        snapshot=snapshot, rules=rules)
    return RescueContext(incident, lead_order, product, destination, group, incidents, members, assessment, rules,
                         {s.id: s.reliability_score for s in db.query(Supplier).all()})


def update_incidents(db: Session, context: RescueContext, **fields) -> None:
    """Apply the same field values to every incident covered by the consolidated plan."""
    for incident in context.incidents:
        for name, value in fields.items():
            setattr(incident, name, value)
    db.flush()

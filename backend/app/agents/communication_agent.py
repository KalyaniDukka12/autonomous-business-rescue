from sqlalchemy.orm import Session

from app.agents.tools import audit
from app.models.domain_models import CustomerOrder, Incident, Product, Supplier, SupplierProduct
from app.services.narrative_service import NarrativeService
from app.utils import utcnow

AUDIENCES = ("customer", "supplier", "warehouse_operations", "executive_leadership")


def _status(incident: Incident) -> str:
    execution = incident.execution or {}
    if execution.get("status") == "FAILED" or incident.status == "EXECUTION_FAILED":
        return "EXECUTION_FAILED"
    if execution.get("status") == "EXECUTED":
        return "EXECUTED"
    return "ESCALATED" if incident.escalation_required or incident.status == "ESCALATED" else "PROPOSED"


def build_message_facts(db: Session, incident: Incident) -> dict:
    """Everything a message may mention, taken from stored, verified records only."""
    decision = incident.decision or {}
    execution = incident.execution or {}
    member_ids = decision.get("member_incident_ids") or [incident.id]
    members = db.query(Incident).filter(Incident.id.in_(member_ids)).order_by(Incident.id).all() or [incident]
    orders = [db.get(CustomerOrder, m.order_id) for m in members if m.order_id]
    product = db.get(Product, incident.product_id)
    option_id = execution.get("option_id")
    option = next((o for o in decision.get("options", []) if o["option_id"] == option_id), None)
    procurement = (option or {}).get("plan", {}).get("procurement")
    backup = db.get(Supplier, procurement["supplier_id"]) if procurement else None
    primary = db.get(Supplier, incident.supplier_id) if incident.supplier_id else None
    supplier, role = (backup, "backup") if backup else ((primary, "primary") if primary else (None, "none"))
    status = _status(incident)
    if supplier is None and status == "ESCALATED":
        row = (db.query(SupplierProduct, Supplier).join(Supplier, Supplier.id == SupplierProduct.supplier_id)
               .filter(SupplierProduct.product_id == incident.product_id).first())
        supplier, role = (row[1], "backup") if row else (None, "none")
    shortage = (decision.get("shortage_assessment") or {}).get("local_gap", 0)  # units missing at the fulfilling hub
    return {
        "incident_id": incident.id, "order_ids": [o.id for o in orders], "customers": sorted({o.customer_name for o in orders}),
        "product": {"id": product.id, "name": product.name}, "status": status,
        "status_description": STATUS_DESCRIPTIONS[status],
        "shortage": shortage,
        "shortage_description": f"{shortage} units were missing from stock at the fulfilling hub before the recovery plan",
        "sla_penalty_per_day": sum(o.sla_penalty_per_day for o in orders),
        "option": ({"title": option["title"], "strategy": option["strategy"], "late_days": option["late_days"],
                    "total_cost": option["cost"]} if option else {}),
        "transfers": execution.get("transfers", []), "purchase_order_id": execution.get("purchase_order_id")
        or incident.purchase_order_id,
        "procurement_quantity": procurement["quantity"] if procurement else None,
        "supplier": {"id": supplier.id, "name": supplier.name} if supplier else None, "supplier_role": role,
    }


STATUS_DESCRIPTIONS = {
    "EXECUTED": "The recovery plan has been carried out (simulated) and the shortage is being covered",
    "ESCALATED": "No feasible recovery plan exists and the incident was escalated to executive leadership",
    "EXECUTION_FAILED": "The recovery plan could not be carried out and was rolled back",
    "PROPOSED": "A recovery plan is proposed and awaiting approval",
}


def scope_facts(audience: str, facts: dict) -> dict:
    """Give each audience only what it may see: customers never get internal costs or supplier
    identities; suppliers never get customer names, SLA terms or our costs."""
    common = {k: facts[k] for k in ("incident_id", "product", "status", "status_description", "shortage",
                                    "shortage_description", "order_ids")}
    if audience == "customer":
        scoped = {**common, "customers": facts["customers"], "option": {"late_days": facts["option"].get("late_days", 0)}}
        if facts["status"] == "ESCALATED":
            scoped["sla_penalty_per_day"] = facts["sla_penalty_per_day"]
        return scoped
    if audience == "supplier":
        return {**{k: common[k] for k in ("product", "status", "shortage", "order_ids")}, "supplier": facts["supplier"],
                "supplier_role": facts["supplier_role"], "purchase_order_id": facts["purchase_order_id"],
                "procurement_quantity": facts["procurement_quantity"]}
    if audience == "warehouse_operations":
        return {**common, "transfers": [{k: leg[k] for k in ("source", "destination", "quantity")}
                                        for leg in facts["transfers"]]}
    return facts  # executive leadership sees everything


def draft_communications(db: Session, incident_id: str, narrative: NarrativeService | None = None) -> list[dict]:
    narrative = narrative or NarrativeService()
    incident = db.get(Incident, incident_id)
    facts = build_message_facts(db, incident)
    now = utcnow().isoformat()
    drafts = []
    for audience in AUDIENCES:
        message, source = narrative.message(audience, scope_facts(audience, facts))
        drafts.append({"audience": audience, "subject": message.subject, "body": message.body,
                       "message": message.body, "source": source, "status": "DRAFT", "edited": False,
                       "generated_at": now, "sent": False})
    group = db.query(Incident).filter(Incident.group_id == incident.group_id).all() if incident.group_id else [incident]
    for member in group:
        member.communications = drafts
    db.commit()
    audit(db, "communication", "DRAFTS_CREATED",
          {"draft_count": len(drafts), "sources": sorted({d["source"] for d in drafts}), "emails_sent": 0}, incident_id)
    return drafts

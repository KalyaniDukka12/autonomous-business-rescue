from sqlalchemy.orm import Session

from app.agents.tools import audit
from app.models.domain_models import CustomerOrder, PurchaseOrder, Supplier
from app.schemas.contracts import EvidenceRecord, InvestigationOutput
from app.services.anomaly_service import detect_supplier_anomalies
from app.services.inventory_service import InventorySnapshot
from app.services.narrative_service import NarrativeService
from app.services.rescue_context import build_context, update_incidents
from app.utils import as_utc


def investigate(db: Session, incident_id: str, narrative: NarrativeService | None = None,
                snapshot: InventorySnapshot | None = None) -> InvestigationOutput:
    narrative = narrative or NarrativeService()
    context = build_context(db, incident_id, snapshot=snapshot)
    assessment, incident, product = context.assessment, context.incident, context.product
    po = db.get(PurchaseOrder, incident.purchase_order_id) if incident.purchase_order_id else None
    supplier = db.get(Supplier, incident.supplier_id) if incident.supplier_id else None
    anomaly = next((a for a in detect_supplier_anomalies(db, context.rules) if supplier and a.supplier_id == supplier.id), None)

    facts, evidence = [], []
    for member in context.members:
        order = db.get(CustomerOrder, member.order_id)
        facts.append(f"{order.id} ({order.customer_name}) still requires {member.requirement} units of "
                     f"{product.name} ({product.id}); SLA penalty ${order.sla_penalty_per_day:,.0f}/day.")
        evidence.append(EvidenceRecord(source_type="customer_order", record_id=order.id,
                                       finding=f"Customer {order.customer_name}; due {as_utc(order.expected_delivery_date).isoformat()}; "
                                               f"requirement {member.requirement}."))
    for warehouse_id, stock in sorted(assessment.snapshot.stocks.items()):
        evidence.append(EvidenceRecord(source_type="inventory", record_id=f"{warehouse_id}:{product.id}",
                                       finding=f"{stock.on_hand} on hand, {stock.reserved} reserved, {stock.available} available."))
    facts.append(f"{assessment.local_available} units are available at {context.destination}; "
                 f"{assessment.transferable} more can be transferred from other hubs.")
    if po:
        facts.append(f"{po.id} from {po.supplier_id} ({po.quantity} units) is {po.status} with a {po.delay_days}-day delay.")
        evidence.append(EvidenceRecord(source_type="purchase_order", record_id=po.id,
                                       finding=f"{po.quantity} units; status {po.status}; delay {po.delay_days} days; "
                                               f"expected {as_utc(po.expected_delivery_date).isoformat()}."))
    if supplier:
        evidence.append(EvidenceRecord(source_type="supplier", record_id=supplier.id,
                                       finding=f"Reliability {supplier.reliability_score:.0%}."))
    if anomaly and anomaly.is_anomaly:
        facts.append(f"{supplier.id} shows a statistical delay anomaly ({anomaly.severity}): {anomaly.reason}.")
        evidence.append(EvidenceRecord(source_type="supplier_performance", record_id=supplier.id, finding=anomaly.reason))
    if context.group:
        evidence.append(EvidenceRecord(source_type="incident_group", record_id=context.group.id,
                                       finding="; ".join(r["detail"] for r in context.group.rationale)))

    inferred = [f"The uncovered requirement is {assessment.shortage} units after local stock and transfers."]
    if po:
        inferred.append(f"The shortage is probably caused by the delay of {po.id}.")
    missing, assumptions = [], []
    if po is None:
        missing.append("No delayed purchase order is linked to this incident, so the supply-side cause is unverified.")
    else:
        assumptions.append(f"{po.supplier_id}'s recovery date for {po.id} is not independently confirmed.")
    if anomaly is None or anomaly.method == "insufficient_data":
        missing.append("Supplier performance history is too short for statistical analysis.")
    assumptions.append("Competing demand from orders outside this incident is not modelled.")

    checks = [bool(context.members), len(assessment.snapshot.stocks) >= 2, po is not None, supplier is not None,
              anomaly is not None and anomaly.method != "insufficient_data"]
    confidence = round(0.4 + 0.6 * sum(checks) / len(checks), 2)

    narrative_facts = {
        "incident_id": incident.id, "order_ids": context.order_ids,
        "customers": [db.get(CustomerOrder, oid).customer_name for oid in context.order_ids],
        "product": {"id": product.id, "name": product.name}, "requirement": assessment.requirement,
        "local_available": assessment.local_available, "transferable": assessment.transferable,
        "shortage": assessment.shortage, "supplier_id": supplier.id if supplier else None,
        "purchase_order_id": po.id if po else None, "po_delay_days": po.delay_days if po else None,
        "anomaly_reason": anomaly.reason if anomaly and anomaly.is_anomaly else None,
        "confirmed_facts": facts, "missing_information": missing,
    }
    root_cause, source = narrative.root_cause(narrative_facts)
    report = InvestigationOutput(
        incident_id=incident_id, confirmed_facts=facts, inferred_conclusions=inferred,
        missing_information=missing, unverified_assumptions=assumptions, evidence=evidence,
        confidence=confidence, shortage_quantity=assessment.shortage,
        shortage_assessment={k: v for k, v in assessment.to_dict().items() if k != "snapshot"},
        inventory_snapshot=assessment.snapshot.to_dict(), root_cause_narrative=root_cause, narrative_source=source)
    update_incidents(db, context, investigation=report.model_dump(mode="json"), status="INVESTIGATED")
    db.commit()
    audit(db, "investigation", "EVIDENCE_BUILT",
          {"evidence_count": len(evidence), "shortage": assessment.shortage, "narrative_source": source}, incident_id)
    return report

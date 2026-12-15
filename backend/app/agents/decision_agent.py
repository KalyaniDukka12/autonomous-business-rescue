import uuid

from sqlalchemy.orm import Session

from app.agents.tools import audit
from app.models.domain_models import ApprovalRequest, Incident, PurchaseOrder, Supplier, SupplierProduct
from app.services.decision_engine import (
    Candidate, expedite_vs_penalty, explain_winner, generate_options, rejected_option_ids, score_options,
)
from app.services.inventory_service import InventorySnapshot
from app.services.narrative_service import NarrativeService
from app.services.rescue_context import build_context, update_incidents
from app.services.rules_service import load_weights
from app.utils import utcnow


def make_decision(db: Session, incident_id: str, narrative: NarrativeService | None = None,
                  thread_id: str | None = None) -> dict:
    """Generate, score and rank recovery options; create a PENDING approval for the winner.

    The inventory snapshot taken during investigation is reused so investigation and decision
    reason about identical stock. Options already rejected by a reviewer are excluded."""
    narrative = narrative or NarrativeService()
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise ValueError(f"Incident not found: {incident_id}")
    stored = (incident.investigation or {}).get("inventory_snapshot")
    ctx = build_context(db, incident_id, snapshot=InventorySnapshot.from_dict(stored) if stored else None)

    po = db.get(PurchaseOrder, ctx.incident.purchase_order_id) if ctx.incident.purchase_order_id else None
    if po is not None and po.product_id != ctx.product.id:
        po = None
    rows = (db.query(SupplierProduct, Supplier).join(Supplier, Supplier.id == SupplierProduct.supplier_id)
            .filter(SupplierProduct.product_id == ctx.product.id, Supplier.active.is_(True)).all())
    candidates = [Candidate(supplier, terms) for terms, supplier in rows if supplier.id != ctx.incident.supplier_id]
    rejected = rejected_option_ids(db, [i.id for i in ctx.incidents])
    options, skipped, excluded = generate_options(ctx, po, candidates, rejected)
    weights, weights_source = load_weights(db)
    ranked = score_options(options, weights, ctx.rules)
    selected = ranked[0] if ranked else None
    escalation = selected is None
    reasons = explain_winner(ranked)
    proof = expedite_vs_penalty(ctx, ranked)
    cheapest = min(ranked, key=lambda o: o["cost"]) if ranked else None
    cost_warning = (f"The recommended option costs ${selected['cost'] - cheapest['cost']:,.0f} more than the cheapest option "
                    f"({cheapest['option_id']}). The extra spend buys faster or more complete delivery; confirm it is justified."
                    if selected and cheapest and selected["option_id"] != cheapest["option_id"] else None)

    facts = {
        "incident_id": incident_id, "recommended_option": selected["option_id"] if selected else None,
        "options": [{k: o[k] for k in ("option_id", "title", "cost", "delivery_days", "feasible", "total_score",
                                       "late_days", "scores")} for o in ranked],
        "weights": weights, "winning_reasons": reasons, "expedite_vs_penalty": proof,
    }
    tradeoff, source = narrative.tradeoffs(facts)

    approval_id = None
    if selected is not None:
        approval_id = f"APR-{uuid.uuid4().hex[:10].upper()}"
        db.add(ApprovalRequest(id=approval_id, incident_id=ctx.incident.id, status="PENDING",
                               selected_option=selected["option_id"], option_snapshot=selected,
                               workflow_thread_id=thread_id, created_at=utcnow()))
    report = {
        "incident_id": incident_id, "options": ranked,
        "recommended_option": selected["option_id"] if selected else None,
        "approval_id": approval_id, "escalation_required": escalation,
        "escalation_reason": ("All feasible options were rejected" if excluded and escalation else
                              "No feasible recovery option exists under current stock, supplier capacity and rules")
        if escalation else None,
        "weights": weights, "weights_source": weights_source, "winning_reasons": reasons,
        "expedite_vs_penalty": proof, "cost_warning": cost_warning, "strategies_not_generated": skipped,
        "excluded_options": excluded,
        "shortage_assessment": {k: v for k, v in ctx.assessment.to_dict().items() if k != "snapshot"},
        "inventory_snapshot": ctx.assessment.snapshot.to_dict(),
        "group_id": ctx.group.id if ctx.group else None, "member_incident_ids": [i.id for i in ctx.incidents],
        "tradeoff_narrative": tradeoff.model_dump(), "narrative_source": source,
        "evaluated_at": utcnow().isoformat(),
    }
    update_incidents(db, ctx, decision=report, escalation_required=escalation,
                     status="ESCALATED" if escalation else "AWAITING_APPROVAL")
    db.commit()
    audit(db, "decision", "OPTIONS_SCORED",
          {"approval_id": approval_id, "recommended": report["recommended_option"], "escalation_required": escalation,
           "option_count": len(ranked), "weights_source": weights_source, "narrative_source": source}, incident_id)
    return report

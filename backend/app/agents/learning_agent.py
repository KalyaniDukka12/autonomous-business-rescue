"""Learns from resolved incidents. It records outcomes, finds similar history with TF-IDF and
recommends prevention steps. It never changes business rules or scoring weights."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.agents.tools import audit
from app.models.domain_models import Incident, IncidentHistory, Product, Supplier
from app.services.narrative_service import NarrativeService
from app.services.rules_service import load_rules
from app.utils import as_utc, utcnow


def _history_text(row: IncidentHistory) -> str:
    return " ".join(filter(None, [row.summary, row.resolution, row.selected_strategy, row.supplier_id, row.product_id]))


def find_similar_incidents(db: Session, query_text: str, supplier_id: str | None, product_id: str | None,
                           exclude_id: str | None, min_score: float, limit: int = 5) -> list[dict]:
    """SQL pre-filter on supplier/product, then TF-IDF cosine similarity on the text."""
    query = db.query(IncidentHistory)
    if exclude_id:
        query = query.filter(IncidentHistory.id != exclude_id)
    filters = [c for c in (IncidentHistory.supplier_id == supplier_id if supplier_id else None,
                           IncidentHistory.product_id == product_id if product_id else None) if c is not None]
    rows = query.filter(or_(*filters)).all() if filters else []
    rows = rows or query.all()
    if not rows:
        return []
    try:
        matrix = TfidfVectorizer(stop_words="english").fit_transform([_history_text(r) for r in rows] + [query_text])
    except ValueError:  # empty vocabulary
        return []
    scores = cosine_similarity(matrix[-1], matrix[:-1]).flatten()
    ranked = sorted(zip(scores, rows), key=lambda pair: -pair[0])[:limit]
    return [{"history_id": r.id, "similarity": round(float(s), 3), "supplier_id": r.supplier_id,
             "product_id": r.product_id, "summary": r.summary, "strategy": r.selected_strategy,
             "estimated_cost": r.estimated_cost, "actual_cost": r.actual_cost, "resolution": r.resolution,
             "outcome": r.supplier_outcome, "resolution_hours": r.resolution_hours}
            for s, r in ranked if s >= min_score]


def supplier_patterns(db: Session, supplier_id: str | None, product_id: str | None, exclude_id: str | None) -> dict:
    rows = db.query(IncidentHistory).filter(IncidentHistory.id != (exclude_id or "")).all()
    by_supplier = [r for r in rows if supplier_id and r.supplier_id == supplier_id]
    by_product = [r for r in rows if product_id and r.product_id == product_id]
    delays = [r.supplier_outcome.get("delay_days") for r in by_supplier
              if r.supplier_outcome and r.supplier_outcome.get("delay_days") is not None]
    return {"supplier_incident_count": len(by_supplier), "product_incident_count": len(by_product),
            "average_supplier_delay_days": round(sum(delays) / len(delays), 1) if delays else None}


def python_recommendations(patterns: dict, supplier: Supplier | None, product: Product | None,
                           strategy: str | None, similar: list[dict], anomaly: dict | None) -> list[str]:
    recs = []
    if supplier and patterns["supplier_incident_count"] >= 2:
        avg = patterns["average_supplier_delay_days"]
        recs.append(f"{supplier.id} appears in {patterns['supplier_incident_count']} earlier incidents"
                    + (f" with an average delay of {avg} days" if avg is not None else "")
                    + "; review its share of allocation and the backup-supplier split.")
    if product and patterns["product_incident_count"] >= 2:
        recs.append(f"{product.id} has been disrupted {patterns['product_incident_count']} times before; "
                    f"review its safety-stock level.")
    if anomaly and anomaly.get("is_anomaly"):
        recs.append(f"{anomaly['supplier_id']} shows a statistical delay anomaly ({anomaly['severity']}); "
                    f"schedule a supplier performance review.")
    costs = [s["actual_cost"] for s in similar if s["strategy"] == strategy and s["actual_cost"] is not None]
    if strategy and costs:
        recs.append(f"Similar past incidents resolved with {strategy} cost ${sum(costs) / len(costs):,.0f} on average.")
    if not recs:
        recs.append("No recurring pattern found yet; keep monitoring supplier delay rates.")
    return recs


def learn_from_incident(db: Session, incident_id: str, narrative: NarrativeService | None = None) -> dict:
    narrative = narrative or NarrativeService()
    incident = db.get(Incident, incident_id)
    rules = load_rules(db)
    decision, execution = incident.decision or {}, incident.execution or {}
    option = next((o for o in decision.get("options", []) if o["option_id"] == execution.get("option_id")), None)
    strategy = option["strategy"] if option else "ESCALATED"
    supplier = db.get(Supplier, incident.supplier_id) if incident.supplier_id else None
    product = db.get(Product, incident.product_id) if incident.product_id else None
    narrative_text = ((incident.investigation or {}).get("root_cause_narrative") or {}).get("summary", "")
    members = decision.get("member_incident_ids") or [incident.id]
    rule = (incident.detection_evidence or {}).get("threshold_rule") or {}
    po_clause = (f" delayed purchase order {rule['purchase_order_id']} by {rule['observed_delay_days']} days"
                 if rule.get("purchase_order_id") and rule.get("observed_delay_days") is not None else "")
    # concise, descriptive text: the same wording is stored for future similarity lookups
    summary = (f"{supplier.name} ({supplier.id}){po_clause} affecting {product.name if product else 'product'}"
               f" shipment and customer orders {', '.join(members)}; strategy {strategy}"
               if supplier else f"Stockout of {product.name if product else 'product'} for customer orders "
                                f"{', '.join(members)} with no supplier disruption; strategy {strategy}")
    history_id = f"HIST-{incident.id}"

    anomaly = (incident.detection_evidence or {}).get("supplier_anomaly")
    similar = find_similar_incidents(db, summary, incident.supplier_id, incident.product_id, history_id,
                                     rules.get("SIMILARITY_MIN_SCORE"))
    patterns = supplier_patterns(db, incident.supplier_id, incident.product_id, history_id)
    recs = python_recommendations(patterns, supplier, product, strategy, similar, anomaly)
    wording, source = narrative.prevention({"supplier_id": incident.supplier_id, "product_id": incident.product_id,
                                            "patterns": patterns, "python_recommendations": recs,
                                            "similar_incident_ids": [s["history_id"] for s in similar]})
    now = utcnow()
    hours = round((now - as_utc(incident.created_at)).total_seconds() / 3600, 2)
    outcome = {"supplier_id": incident.supplier_id, "reliability_score": supplier.reliability_score if supplier else None,
               "anomaly_severity": anomaly["severity"] if anomaly else "NONE",
               "delay_days": (option or {}).get("late_days"), "on_time": ((option or {}).get("late_days") == 0) if option else False}
    row = db.get(IncidentHistory, history_id)
    if row is None:
        row = IncidentHistory(id=history_id)
        db.add(row)
    row.incident_id, row.supplier_id, row.product_id = incident.id, incident.supplier_id, incident.product_id
    row.summary, row.selected_strategy = summary, strategy
    row.resolution = (f"Executed {option['title']}" if option else "Escalated; no feasible recovery option")
    row.estimated_cost = execution.get("estimated_cost") if execution.get("status") == "EXECUTED" else None
    row.actual_cost = execution.get("actual_cost") if execution.get("status") == "EXECUTED" else None
    row.resolution_hours, row.supplier_outcome, row.resolved_at = hours, outcome, now

    result = {"history_id": history_id, "similar_incidents": similar, "patterns": patterns,
              "recommendations": wording.recommendations or recs, "recommendation_source": source,
              "recorded": {"strategy": strategy, "estimated_cost": row.estimated_cost, "actual_cost": row.actual_cost,
                           "resolution_hours": hours, "supplier_outcome": outcome},
              "rules_modified": False}
    group = db.query(Incident).filter(Incident.group_id == incident.group_id).all() if incident.group_id else [incident]
    for member in group:
        member.learning, member.resolved_at = result, now
    db.commit()
    audit(db, "learning", "LESSONS_RECORDED", {"history_id": history_id, "similar_count": len(similar),
                                               "recommendation_source": source}, incident_id)
    return result

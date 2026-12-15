from sqlalchemy.orm import Session

from app.agents.tools import audit
from app.models.domain_models import Incident, PurchaseOrder
from app.schemas.contracts import MonitoringOutput
from app.services.anomaly_service import detect_supplier_anomalies
from app.services.rescue_context import build_context
from app.services.rules_service import load_rules
from app.simulation.cross_incident import group_open_incidents
from app.simulation.impact_calculator import hours_until, priority_components, rescue_priority_score
from app.utils import utcnow


def scan_incidents(db: Session) -> MonitoringOutput:
    """Threshold rules (shortage, supplier delay) combined with statistical supplier anomalies."""
    now = utcnow()
    rules = load_rules(db)
    anomalies = {a.supplier_id: a for a in detect_supplier_anomalies(db, rules)}
    group_open_incidents(db)
    detected = []
    for incident in db.query(Incident).filter(Incident.status == "DETECTED").order_by(Incident.id).all():
        context = build_context(db, incident.id, rules=rules)
        assessment = context.assessment
        po = db.get(PurchaseOrder, incident.purchase_order_id) if incident.purchase_order_id else None
        max_delay = rules.get("MAX_DELAY")
        delayed = po is not None and po.delay_days > max_delay
        anomaly = anomalies.get(incident.supplier_id)
        flagged = bool(anomaly and anomaly.is_anomaly)
        components = priority_components(
            requirement=assessment.requirement, local_gap=assessment.local_gap, shortage=assessment.shortage,
            penalty_per_day=context.total_penalty_per_day, hours_to_due=hours_until(context.earliest_due),
            supplier_delayed=delayed, anomaly_flagged=flagged,
            financial_scale=rules.get("PRIORITY_FINANCIAL_SCALE"),
            time_horizon_hours=rules.get("PRIORITY_TIME_HORIZON_HOURS"))
        score = rescue_priority_score(**components)
        incident.priority_score = score
        evidence = {
            "shortage_quantity": assessment.shortage, "local_gap": assessment.local_gap,
            "requirement": assessment.requirement,
            "threshold_rule": {"rule": "MAX_DELAY", "limit_days": max_delay, "purchase_order_id": incident.purchase_order_id,
                               "observed_delay_days": po.delay_days if po else None, "breached": delayed},
            "supplier_anomaly": anomaly.to_dict() if anomaly else None,
            "priority_components": components, "scanned_at": now.isoformat(),
        }
        incident.detection_evidence = evidence
        detected.append({"incident_id": incident.id, "order_id": incident.order_id, "group_id": incident.group_id,
                         "shortage_quantity": assessment.shortage, "supplier_delay": delayed,
                         "anomaly_severity": anomaly.severity if anomaly else "NONE",
                         "priority_score": score, "priority_components": components})
    db.commit()
    audit(db, "monitoring", "INCIDENT_SCAN", {"detected_count": len(detected),
          "anomalous_suppliers": [s for s, a in anomalies.items() if a.is_anomaly]})
    return MonitoringOutput(incidents=detected, priority_score=max((x["priority_score"] for x in detected), default=0),
                            supplier_anomalies=[a.to_dict() for a in anomalies.values()], scanned_at=now)

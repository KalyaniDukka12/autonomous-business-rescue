"""Explainable cross-incident grouping.

Two incidents are consolidated only when they compete for the same supply: same product,
same fulfilling hub, AND a shared supplier disruption signal (same delayed purchase order,
or the same supplier failing on that product). Incidents merely sharing a supplier but
different products are reported as related, never grouped."""
from itertools import combinations

from sqlalchemy.orm import Session

from app.models.domain_models import AuditLog, CustomerOrder, Incident, IncidentGroup
from app.utils import utcnow

ACTIVE_STATUSES = ("DETECTED", "INVESTIGATED", "AWAITING_APPROVAL")


def _hub(db: Session, incident: Incident) -> str | None:
    order = db.get(CustomerOrder, incident.order_id) if incident.order_id else None
    return order.fulfillment_warehouse_id if order else None


def pair_signals(db: Session, a: Incident, b: Incident) -> list[dict]:
    """Signals linking two incidents; empty when they must not be grouped."""
    if not a.product_id or a.product_id != b.product_id:
        return []
    if _hub(db, a) is None or _hub(db, a) != _hub(db, b):
        return []
    signals = []
    if a.purchase_order_id and a.purchase_order_id == b.purchase_order_id:
        signals.append({"signal": "shared_purchase_order", "detail": f"Both depend on delayed {a.purchase_order_id}"})
    if a.supplier_id and a.supplier_id == b.supplier_id:
        signals.append({"signal": "same_supplier_and_product",
                        "detail": f"{a.supplier_id} is disrupting {a.product_id} for both orders"})
    return signals


def _components(db: Session, incidents: list[Incident]) -> list[tuple[list[Incident], dict]]:
    parent = {i.id: i.id for i in incidents}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    evidence: dict[frozenset, list[dict]] = {}
    for a, b in combinations(incidents, 2):
        signals = pair_signals(db, a, b)
        if signals:
            parent[find(a.id)] = find(b.id)
            evidence[frozenset((a.id, b.id))] = signals
    buckets: dict[str, list[Incident]] = {}
    for incident in incidents:
        buckets.setdefault(find(incident.id), []).append(incident)
    return [(sorted(members, key=lambda i: i.id), evidence) for members in buckets.values() if len(members) > 1]


def _rationale(members: list[Incident], evidence: dict) -> list[dict]:
    ids = {m.id for m in members}
    by_signal: dict[str, dict] = {}
    for pair, signals in evidence.items():
        if pair <= ids:
            for signal in signals:
                entry = by_signal.setdefault(signal["signal"], {"signal": signal["signal"],
                                                                "detail": signal["detail"], "incident_ids": set()})
                entry["incident_ids"] |= pair
    return [{**entry, "incident_ids": sorted(entry["incident_ids"])} for entry in by_signal.values()]


def _next_group_id(db: Session) -> str:
    numbers = [int(g.id.split("-")[1]) for g in db.query(IncidentGroup).all() if g.id.split("-")[-1].isdigit()]
    return f"GRP-{(max(numbers) + 1 if numbers else 1):02d}"


def group_open_incidents(db: Session) -> list[IncidentGroup]:
    """Idempotent: re-running keeps existing group ids and only records new members."""
    active = db.query(Incident).filter(Incident.status.in_(ACTIVE_STATUSES)).order_by(Incident.id).all()
    groups = []
    for members, evidence in _components(db, active):
        existing_ids = {m.group_id for m in members if m.group_id}
        group = db.get(IncidentGroup, sorted(existing_ids)[0]) if existing_ids else None
        rationale = _rationale(members, evidence)
        first = members[0]
        if group is None:
            group = IncidentGroup(id=_next_group_id(db), created_at=utcnow())
            db.add(group)
        member_ids = [m.id for m in members]
        changed = group.member_incident_ids != member_ids
        group.supplier_id, group.product_id = first.supplier_id, first.product_id
        group.purchase_order_id, group.fulfillment_warehouse_id = first.purchase_order_id, _hub(db, first)
        group.lead_incident_id, group.member_incident_ids, group.rationale = first.id, member_ids, rationale
        db.flush()
        for member in members:
            member.group_id = group.id
        if changed:
            db.add(AuditLog(incident_id=first.id, agent="cross_incident", action="INCIDENTS_GROUPED",
                            details={"group_id": group.id, "incident_ids": member_ids, "rationale": rationale},
                            created_at=utcnow()))
        groups.append(group)
    db.commit()
    return groups


def group_related_incidents(db: Session, incident_id: str) -> dict:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise ValueError(f"Incident not found: {incident_id}")
    group = db.get(IncidentGroup, incident.group_id) if incident.group_id else None
    related = []
    if incident.supplier_id:
        related = [i.id for i in db.query(Incident).filter(Incident.supplier_id == incident.supplier_id,
                                                           Incident.id != incident.id).order_by(Incident.id).all()
                   if not group or i.group_id != group.id]
    return {
        "group_id": group.id if group else None,
        "incident_ids": list(group.member_incident_ids) if group else [incident.id],
        "lead_incident_id": group.lead_incident_id if group else incident.id,
        "shared_root_cause": incident.root_cause_id,
        "rationale": list(group.rationale) if group else [],
        "related_supplier_incident_ids": related,
        "note": ("Related incidents share the supplier but a different product/hub; they are not consolidated."
                 if related else None),
    }

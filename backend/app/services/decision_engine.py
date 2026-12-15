"""Deterministic option generation and scoring. No LLM, no database writes.

Strategies are generated only when their feasibility conditions hold. Every score is a
0-100 value; the weighted total uses weights from business rules. The LLM never sees or
alters a number produced here."""
import math
from dataclasses import dataclass

from app.models.domain_models import ApprovalRequest, PurchaseOrder, Supplier, SupplierProduct
from app.services.inventory_service import TransferPlan, allocate_by_priority
from app.services.rescue_context import RescueContext
from app.simulation.impact_calculator import hours_until
from app.utils import as_utc, utcnow

CRITERIA = ("cost_efficiency", "delivery_feasibility", "supplier_reliability", "customer_impact", "operational_risk")
CRITERION_LABELS = {"cost_efficiency": "cost efficiency", "delivery_feasibility": "delivery feasibility",
                    "supplier_reliability": "supplier reliability", "customer_impact": "customer impact",
                    "operational_risk": "operational risk"}
OPEN_PO_STATUSES = ("OPEN", "DELAYED", "IN_TRANSIT")


@dataclass
class Candidate:
    supplier: Supplier
    terms: SupplierProduct


def late_days_for(delivery_hours: float, hours_to_due: float, tolerance_hours: float) -> int:
    if delivery_hours <= hours_to_due + tolerance_hours:
        return 0
    return math.ceil((delivery_hours - hours_to_due - tolerance_hours) / 24)


def _transfer_dicts(plan: TransferPlan | None) -> list[dict]:
    return [leg.to_dict() for leg in plan.legs] if plan else []


def _build_option(ctx: RescueContext, *, option_id: str, strategy: str, title: str, description: str,
                  transfers: TransferPlan | None, procurement: dict | None, wait_po: PurchaseOrder | None,
                  delivery_hours: float, partial_ship: bool, reliability: float, hours_to_due: float) -> dict:
    rules, assessment = ctx.rules, ctx.assessment
    requirement = assessment.requirement
    transferred = transfers.quantity if transfers else 0
    late_days = late_days_for(delivery_hours, hours_to_due, rules.get("ON_TIME_TOLERANCE_HOURS"))
    on_time_qty = requirement if late_days == 0 else (min(requirement, assessment.local_available + transferred)
                                                      if partial_ship else 0)
    late_qty = requirement - on_time_qty
    per_day = ctx.total_penalty_per_day
    prorated = partial_ship and rules.get("SPLIT_PRORATE_PENALTY") >= 1 and requirement > 0
    penalty = per_day * late_days * ((late_qty / requirement) if prorated else 1.0)
    transfer_cost = transfers.cost if transfers else 0.0
    procurement_cost = procurement["total_cost"] if procurement else 0.0
    risk_points = (len(transfers.legs) * rules.get("RISK_TRANSFER_LEG") if transfers else 0)
    risk_points += rules.get("RISK_EXTERNAL_PROCUREMENT") if procurement else 0
    risk_points += rules.get("RISK_SPLIT_SHIPMENT") if partial_ship else 0
    risk_points += rules.get("RISK_DELAYED_PO_DEPENDENCY") if wait_po else 0
    destination_stock = assessment.local_available + transferred
    return {
        "option_id": option_id, "strategy": strategy, "title": title, "description": description, "feasible": True,
        "plan": {"transfers": _transfer_dicts(transfers), "procurement": procurement,
                 "wait_purchase_order_id": wait_po.id if wait_po else None,
                 "partial_shipment": partial_ship, "on_time_quantity": on_time_qty, "late_quantity": late_qty,
                 "reservation_preview": allocate_by_priority(ctx.members, destination_stock)},
        "cost_breakdown": {"procurement": round(procurement_cost, 2), "transfer": round(transfer_cost, 2),
                           "sla_penalty": round(penalty, 2),
                           "total": round(procurement_cost + transfer_cost + penalty, 2)},
        "cost": round(procurement_cost + transfer_cost + penalty, 2),
        "delivery_days": round(delivery_hours / 24, 2), "late_days": late_days,
        "on_time_fraction": round(on_time_qty / requirement, 4) if requirement else 1.0,
        "reliability": round(reliability, 4), "risk_points": risk_points,
        "supplier_id": procurement["supplier_id"] if procurement else (wait_po.supplier_id if wait_po else None),
        "transfer_quantity": transferred,
        "transfer_warehouse_id": transfers.legs[0].source if transfers and transfers.legs else None,
        "rescue_quantity": procurement["quantity"] if procurement else 0,
    }


def _procurement(ctx: RescueContext, candidate: Candidate, quantity: int) -> dict:
    unit_price = round(ctx.product.unit_cost * (1 + candidate.terms.expedite_premium_pct), 2)
    return {"supplier_id": candidate.supplier.id, "supplier_name": candidate.supplier.name, "quantity": quantity,
            "unit_price": unit_price, "premium_pct": candidate.terms.expedite_premium_pct,
            "lead_days": candidate.terms.lead_time_days, "total_cost": round(unit_price * quantity, 2)}


def generate_options(ctx: RescueContext, po: PurchaseOrder | None, candidates: list[Candidate],
                     excluded_option_ids: set[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (options, strategies_not_generated_with_reasons, options_excluded_by_reviewer)."""
    assessment, rules = ctx.assessment, ctx.rules
    hours_to_due = hours_until(ctx.earliest_due)
    transfers = assessment.transfer_plan
    transfer_hours = (transfers.lead_days * 24) if transfers.quantity else 0
    options: list[dict] = []
    skipped: list[dict] = []

    def make(**kwargs) -> dict:
        return _build_option(ctx, **kwargs)

    if assessment.local_gap == 0:
        options.append(make(option_id="FULFIL_FROM_STOCK", strategy="FULFIL_FROM_STOCK",
                            title="Fulfil from local stock",
                            description=f"{ctx.destination} already holds enough unreserved stock; reserve it for the order(s).",
                            transfers=None, procurement=None, wait_po=None, delivery_hours=0, partial_ship=False,
                            reliability=rules.get("INTERNAL_RELIABILITY"), hours_to_due=hours_to_due))
    elif assessment.shortage == 0:
        options.append(make(option_id="INTER_WAREHOUSE_TRANSFER", strategy="WAREHOUSE_TRANSFER",
                            title="Inter-warehouse rebalancing",
                            description=f"Transfer {transfers.quantity} units to {ctx.destination} from "
                                        + ", ".join(leg.source for leg in transfers.legs) + ".",
                            transfers=transfers, procurement=None, wait_po=None, delivery_hours=transfer_hours,
                            partial_ship=False, reliability=rules.get("INTERNAL_RELIABILITY"), hours_to_due=hours_to_due))
    else:
        shortage, gap = assessment.shortage, assessment.local_gap
        for cand in sorted(candidates, key=lambda c: c.supplier.id):
            sid, lead_hours = cand.supplier.id, cand.terms.lead_time_days * 24
            capacity = cand.terms.available_capacity
            if capacity < shortage:
                skipped.append({"strategy": f"SUPPLIER_{sid}",
                                "reason": f"{sid} has {capacity} units of capacity but {shortage} are needed"})
                continue
            reliability = cand.supplier.reliability_score
            if transfers.quantity:
                options.append(make(
                    option_id=f"HYBRID_TRANSFER_SUPPLIER_{sid}", strategy="HYBRID_TRANSFER_SUPPLIER",
                    title=f"Hybrid: warehouse transfer + {cand.supplier.name}",
                    description=f"Transfer {transfers.quantity} units to {ctx.destination} and buy {shortage} units from {sid}.",
                    transfers=transfers, procurement=_procurement(ctx, cand, shortage), wait_po=None,
                    delivery_hours=max(transfer_hours, lead_hours), partial_ship=False,
                    reliability=reliability, hours_to_due=hours_to_due))
            if capacity >= gap:
                options.append(make(
                    option_id=f"SUPPLIER_{sid}", strategy="ALT_SUPPLIER",
                    title=f"Alternative supplier: {cand.supplier.name}",
                    description=f"Buy {gap} units from {sid} (lead time {cand.terms.lead_time_days} day(s)); no stock transfers.",
                    transfers=None, procurement=_procurement(ctx, cand, gap), wait_po=None,
                    delivery_hours=lead_hours, partial_ship=False, reliability=reliability, hours_to_due=hours_to_due))
            ships_now = assessment.local_available + transfers.quantity
            if late_days_for(lead_hours, hours_to_due, rules.get("ON_TIME_TOLERANCE_HOURS")) > 0 and ships_now > 0:
                options.append(make(
                    option_id=f"SPLIT_SHIPMENT_{sid}", strategy="SPLIT_SHIPMENT",
                    title=f"Split shipment: ship {ships_now} now, remainder via {cand.supplier.name}",
                    description=f"Ship {ships_now} units on time"
                                + (f" after transferring {transfers.quantity} units" if transfers.quantity else "")
                                + f"; deliver the remaining {shortage} units once {sid} supplies them.",
                    transfers=transfers if transfers.quantity else None,
                    procurement=_procurement(ctx, cand, shortage), wait_po=None, delivery_hours=max(transfer_hours, lead_hours),
                    partial_ship=True, reliability=reliability, hours_to_due=hours_to_due))
        if not candidates:
            skipped.append({"strategy": "ALT_SUPPLIER", "reason": "No active backup supplier lists this product"})
        if po is not None and po.status in OPEN_PO_STATUSES and po.quantity >= shortage:
            eta_hours = max(0.0, (as_utc(po.expected_delivery_date) - utcnow()).total_seconds() / 3600)
            supplier = po.supplier_id
            options.append(make(
                option_id="WAIT_PRIMARY", strategy="WAIT_PRIMARY",
                title="Wait for primary supplier and absorb SLA exposure",
                description=f"Hold fulfilment until {po.id} from {supplier} arrives"
                            + (f"; transfer {transfers.quantity} units meanwhile." if transfers.quantity else "."),
                transfers=transfers if transfers.quantity else None, procurement=None, wait_po=po,
                delivery_hours=max(transfer_hours, eta_hours), partial_ship=False,
                reliability=ctx_supplier_reliability(ctx, po), hours_to_due=hours_to_due))
        else:
            skipped.append({"strategy": "WAIT_PRIMARY",
                            "reason": "No open purchase order covers the shortage" if po is None
                            else f"{po.id} ({po.status}, {po.quantity} units) cannot cover {shortage} units"})
    excluded = [{"option_id": o["option_id"], "reason": "Rejected earlier by a reviewer"}
                for o in options if o["option_id"] in excluded_option_ids]
    options = [o for o in options if o["option_id"] not in excluded_option_ids]
    return options, skipped, excluded


def ctx_supplier_reliability(ctx: RescueContext, po: PurchaseOrder) -> float:
    supplier = ctx.supplier_reliability.get(po.supplier_id)
    return supplier if supplier is not None else 0.0


def score_options(options: list[dict], weights: dict[str, float], rules) -> list[dict]:
    """Attach per-criterion scores, weighted contributions and the final score; sort best first."""
    if not options:
        return []
    costs = [o["cost"] for o in options]
    low, high = min(costs), max(costs)
    for option in options:
        cost_score = 100.0 if high == low else 100.0 * (high - option["cost"]) / (high - low)
        scores = {
            "cost_efficiency": cost_score,
            "delivery_feasibility": max(0.0, 100.0 - rules.get("LATE_DAY_SCORE_PENALTY") * option["late_days"]),
            "supplier_reliability": 100.0 * option["reliability"],
            "customer_impact": 100.0 * option["on_time_fraction"],
            "operational_risk": max(0.0, 100.0 - option["risk_points"]),
        }
        option["scores"] = {k: round(v, 2) for k, v in scores.items()}
        option["weighted_contributions"] = {k: round(scores[k] * weights[k], 2) for k in CRITERIA}
        option["total_score"] = round(sum(scores[k] * weights[k] for k in CRITERIA), 2)
    return sorted(options, key=lambda o: (-o["total_score"], o["cost"], o["option_id"]))


def explain_winner(ranked: list[dict]) -> list[str]:
    if not ranked:
        return []
    winner = ranked[0]
    if len(ranked) == 1:
        return [f"{winner['title']} is the only feasible option."]
    runner = ranked[1]
    reasons = [f"{winner['title']} scored {winner['total_score']:.1f} versus {runner['total_score']:.1f} "
               f"for {runner['title']}."]
    diffs = sorted(CRITERIA, key=lambda k: -(winner["weighted_contributions"][k] - runner["weighted_contributions"][k]))
    for key in diffs[:2]:
        gain = winner["weighted_contributions"][key] - runner["weighted_contributions"][key]
        if gain > 0.5:
            reasons.append(f"It leads on {CRITERION_LABELS[key]} ({winner['scores'][key]:.0f} vs {runner['scores'][key]:.0f}).")
    weakest = min(CRITERIA, key=lambda k: winner["weighted_contributions"][k] - runner["weighted_contributions"][k])
    lag = runner["weighted_contributions"][weakest] - winner["weighted_contributions"][weakest]
    if lag > 0.5:
        reasons.append(f"It trails on {CRITERION_LABELS[weakest]} ({winner['scores'][weakest]:.0f} vs {runner['scores'][weakest]:.0f}).")
    return reasons


def expedite_vs_penalty(ctx: RescueContext, ranked: list[dict]) -> dict | None:
    """Prove with arithmetic whether paying to expedite beats absorbing the SLA penalty."""
    wait = next((o for o in ranked if o["strategy"] == "WAIT_PRIMARY"), None)
    expedites = [o for o in ranked if o["plan"]["procurement"] and o["late_days"] < (wait["late_days"] if wait else 0)]
    if wait is None or not expedites:
        return None
    best = min(expedites, key=lambda o: (o["late_days"], o["cost"]))
    per_day = ctx.total_penalty_per_day
    extra_spend = (best["cost_breakdown"]["procurement"] + best["cost_breakdown"]["transfer"]
                   - wait["cost_breakdown"]["transfer"])
    breakeven = round(extra_spend / per_day, 1) if per_day else None
    difference = round(best["cost"] - wait["cost"], 2)
    cheaper = best if difference < 0 else wait
    verdict = (f"Expediting via {best['option_id']} costs ${best['cost']:,.0f} versus ${wait['cost']:,.0f} to wait and absorb "
               f"the SLA penalty ({wait['late_days']} late day(s) at ${per_day:,.0f}/day): "
               f"{'expediting' if cheaper is best else 'absorbing the penalty'} is cheaper by ${abs(difference):,.0f}.")
    if breakeven is not None and difference > 0:
        verdict += f" Expediting only pays off if the delay exceeds {breakeven} days."
    return {"expedite_option_id": best["option_id"], "expedite_total_cost": best["cost"],
            "wait_option_id": wait["option_id"], "wait_total_cost": wait["cost"],
            "sla_penalty_per_day": per_day, "late_days_if_waiting": wait["late_days"],
            "cost_difference": difference, "breakeven_delay_days": breakeven,
            "cheaper_option_id": cheaper["option_id"], "verdict": verdict}


def rejected_option_ids(db, incident_ids: list[str]) -> set[str]:
    rows = db.query(ApprovalRequest).filter(ApprovalRequest.incident_id.in_(incident_ids),
                                            ApprovalRequest.status == "REJECTED").all()
    return {row.selected_option for row in rows}

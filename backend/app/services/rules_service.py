"""Business rules are data: defaults live here, are seeded into `business_rules`, and
can be overridden in the database. Agents never embed thresholds or weights."""
import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.domain_models import BusinessRule

logger = logging.getLogger(__name__)

RULE_DEFAULTS: dict[str, tuple[str, float, str]] = {
    "MAX_DELAY": ("Maximum acceptable supplier delay (days)", 2, "Purchase-order delays above this raise a disruption."),
    "TRANSFER_COST": ("Inter-warehouse freight per unit (USD)", 18, "Cost charged for every unit moved between hubs."),
    "TRANSFER_LEAD_DAYS": ("Inter-warehouse transfer lead time (days)", 1, "Days for stock to arrive at the destination hub."),
    "DONOR_RETAIN_UNITS": ("Units a donor hub must keep", 0, "Stock a hub keeps back when donating to another hub."),
    "MAX_TRANSFER_UNITS": ("Maximum units per transfer plan", 1000, "Upper bound on units moved for one rescue."),
    "ON_TIME_TOLERANCE_HOURS": ("On-time tolerance (hours)", 2, "Slack when comparing lead times with a due date."),
    "INTERNAL_RELIABILITY": ("Internal transfer reliability (0-1)", 0.98, "Reliability assumed for stock already inside the network."),
    "WEIGHT_COST": ("Decision weight: cost efficiency", 0.25, "Share of the final score."),
    "WEIGHT_FEASIBILITY": ("Decision weight: delivery feasibility", 0.25, "Share of the final score."),
    "WEIGHT_RELIABILITY": ("Decision weight: supplier reliability", 0.15, "Share of the final score."),
    "WEIGHT_CUSTOMER": ("Decision weight: customer impact", 0.20, "Share of the final score."),
    "WEIGHT_RISK": ("Decision weight: operational risk", 0.15, "Share of the final score."),
    "LATE_DAY_SCORE_PENALTY": ("Delivery score lost per late day (points)", 20, "Used by delivery feasibility scoring."),
    "RISK_TRANSFER_LEG": ("Risk points per transfer leg", 10, "Operational complexity of moving stock."),
    "RISK_EXTERNAL_PROCUREMENT": ("Risk points for external procurement", 20, "Dependence on a supplier commitment."),
    "RISK_SPLIT_SHIPMENT": ("Risk points for a split shipment", 15, "Two deliveries to coordinate."),
    "RISK_DELAYED_PO_DEPENDENCY": ("Risk points when relying on a delayed PO", 40, "Supply already behind schedule."),
    "SPLIT_PRORATE_PENALTY": ("Prorate SLA penalty on split shipments (1/0)", 1, "Penalty applies to the late share of the order."),
    "ANOMALY_MIN_SAMPLES": ("Minimum baseline samples for z-score", 6, "Below this no statistical anomaly is raised."),
    "ANOMALY_Z_THRESHOLD": ("z-score that flags an anomaly", 2.0, "HIGH severity from this value."),
    "ANOMALY_Z_CRITICAL": ("z-score for critical anomaly", 3.0, "CRITICAL severity from this value."),
    "ANOMALY_MIN_ABS_DELTA": ("Minimum delay-rate increase to flag", 0.05, "Guards against flat baselines (zero std-dev)."),
    "SIMILARITY_MIN_SCORE": ("Minimum TF-IDF similarity to report", 0.1, "Cosine similarity cut-off for similar incidents."),
    "PRIORITY_FINANCIAL_SCALE": ("Daily SLA exposure that maxes the financial score (USD)", 8000, "Used by the rescue priority score."),
    "PRIORITY_TIME_HORIZON_HOURS": ("Hours-to-due horizon for time sensitivity", 96, "Orders due sooner score higher."),
}

WEIGHT_KEYS = {
    "cost_efficiency": "WEIGHT_COST",
    "delivery_feasibility": "WEIGHT_FEASIBILITY",
    "supplier_reliability": "WEIGHT_RELIABILITY",
    "customer_impact": "WEIGHT_CUSTOMER",
    "operational_risk": "WEIGHT_RISK",
}


class InvalidWeightsError(ValueError):
    pass


@dataclass(frozen=True)
class RuleSet:
    values: dict[str, float]

    def get(self, key: str) -> float:
        return self.values[key]

    def weights(self) -> dict[str, float]:
        return {criterion: self.values[rule] for criterion, rule in WEIGHT_KEYS.items()}


def default_rule_values() -> dict[str, float]:
    return {key: spec[1] for key, spec in RULE_DEFAULTS.items()}


def validate_weights(weights: dict[str, float]) -> dict[str, float]:
    if set(weights) != set(WEIGHT_KEYS):
        raise InvalidWeightsError(f"Weights must define exactly: {sorted(WEIGHT_KEYS)}")
    if any(value < 0 for value in weights.values()):
        raise InvalidWeightsError("Weights must not be negative")
    total = sum(weights.values())
    if abs(total - 1.0) > 1e-6:
        raise InvalidWeightsError(f"Weights must sum to 100% (currently {total * 100:.2f}%)")
    return weights


def load_rules(db: Session) -> RuleSet:
    values = default_rule_values()
    values.update({row.id: row.value for row in db.query(BusinessRule).all() if row.id in values})
    return RuleSet(values)


def load_weights(db: Session) -> tuple[dict[str, float], str]:
    """Return (weights, source). Invalid stored weights fall back to the defaults, loudly."""
    rules = load_rules(db)
    try:
        return validate_weights(rules.weights()), "business_rules"
    except InvalidWeightsError as exc:
        logger.error("Invalid configured decision weights, using defaults: %s", exc)
        defaults = default_rule_values()
        return {criterion: defaults[rule] for criterion, rule in WEIGHT_KEYS.items()}, "defaults (configured weights invalid)"


def save_weights(db: Session, weights: dict[str, float]) -> dict[str, float]:
    validate_weights(weights)
    for criterion, rule_id in WEIGHT_KEYS.items():
        row = db.get(BusinessRule, rule_id)
        if row is None:
            name, _, description = RULE_DEFAULTS[rule_id]
            row = BusinessRule(id=rule_id, name=name, value=weights[criterion], description=description)
            db.add(row)
        row.value = weights[criterion]
    db.commit()
    return weights

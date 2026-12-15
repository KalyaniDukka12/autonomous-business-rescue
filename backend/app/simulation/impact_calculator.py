from datetime import datetime

from app.utils import as_utc, utcnow


def rescue_priority_score(customer_impact: float, financial_impact: float,
                          time_sensitivity: float, operational_impact: float) -> float:
    components = (customer_impact, financial_impact, time_sensitivity, operational_impact)
    if any(value < 0 or value > 25 for value in components):
        raise ValueError("Each priority component must be between 0 and 25")
    return round(sum(components), 2)


def priority_components(*, requirement: int, local_gap: int, shortage: int, penalty_per_day: float,
                        hours_to_due: float, supplier_delayed: bool, anomaly_flagged: bool,
                        financial_scale: float, time_horizon_hours: float) -> dict[str, float]:
    """Each component is 0-25 and computed from verified data only."""
    uncovered = (local_gap / requirement) if requirement > 0 else 0.0
    customer = 25 * min(1.0, 0.4 + 0.6 * uncovered) if requirement > 0 else 0.0
    financial = 25 * min(1.0, max(0.0, penalty_per_day) / financial_scale) if financial_scale > 0 else 0.0
    time_pressure = 25 * min(1.0, max(0.0, 1 - hours_to_due / time_horizon_hours)) if time_horizon_hours > 0 else 0.0
    operational = 25 * min(1.0, (0.4 if shortage > 0 else 0.1) + (0.3 if supplier_delayed else 0.0)
                           + (0.3 if anomaly_flagged else 0.0))
    return {"customer_impact": round(customer, 2), "financial_impact": round(financial, 2),
            "time_sensitivity": round(time_pressure, 2), "operational_impact": round(operational, 2)}


def shortage_quantity(required: int, available: int) -> int:
    return max(0, required - available)


def sla_exposure(penalty_per_day: float, delay_days: int) -> float:
    return round(max(0, penalty_per_day) * max(0, delay_days), 2)


def days_until(due: datetime) -> float:
    return (as_utc(due) - utcnow()).total_seconds() / 86400


def hours_until(due: datetime) -> float:
    return days_until(due) * 24

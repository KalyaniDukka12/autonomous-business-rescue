"""Statistical supplier monitoring. A supplier is flagged only when its latest delay rate is
unusually high versus its own history AND there is enough history to say so."""
import math
from dataclasses import asdict, dataclass

from sqlalchemy.orm import Session

from app.models.domain_models import SupplierPerformance
from app.services.rules_service import RuleSet, load_rules


@dataclass(frozen=True)
class SupplierAnomaly:
    supplier_id: str
    samples: int
    latest_delay_rate: float | None
    baseline_mean: float | None
    baseline_std: float | None
    z_score: float | None
    delta: float | None
    method: str  # zscore | flat_baseline | insufficient_data
    is_anomaly: bool
    severity: str  # NONE | HIGH | CRITICAL
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_delay_series(supplier_id: str, delay_rates: list[float], rules: RuleSet) -> SupplierAnomaly:
    """delay_rates are ordered oldest to newest; the last value is tested against the rest."""
    samples = len(delay_rates)
    baseline = delay_rates[:-1]
    min_samples = int(rules.get("ANOMALY_MIN_SAMPLES"))
    if samples == 0 or len(baseline) < min_samples:
        return SupplierAnomaly(supplier_id, samples, delay_rates[-1] if delay_rates else None, None, None, None, None,
                               "insufficient_data", False, "NONE",
                               f"{len(baseline)} baseline samples; at least {min_samples} are required")
    latest = delay_rates[-1]
    mean = sum(baseline) / len(baseline)
    variance = sum((value - mean) ** 2 for value in baseline) / (len(baseline) - 1)
    std = math.sqrt(variance)
    delta = latest - mean
    min_delta = rules.get("ANOMALY_MIN_ABS_DELTA")
    if std < 1e-9:  # zero standard deviation: z-score is undefined, use the absolute increase
        flagged = delta >= min_delta
        severity = "CRITICAL" if delta >= 3 * min_delta else "HIGH"
        return SupplierAnomaly(supplier_id, samples, latest, round(mean, 4), 0.0, None, round(delta, 4),
                               "flat_baseline", flagged, severity if flagged else "NONE",
                               f"Flat baseline; delay rate moved by {delta:+.1%}")
    z = delta / std
    flagged = z >= rules.get("ANOMALY_Z_THRESHOLD") and delta >= min_delta
    severity = "NONE" if not flagged else ("CRITICAL" if z >= rules.get("ANOMALY_Z_CRITICAL") else "HIGH")
    return SupplierAnomaly(supplier_id, samples, latest, round(mean, 4), round(std, 4), round(z, 2),
                           round(delta, 4), "zscore", flagged, severity,
                           f"Delay rate {latest:.1%} vs baseline {mean:.1%} (z={z:.1f})")


def detect_supplier_anomalies(db: Session, rules: RuleSet | None = None) -> list[SupplierAnomaly]:
    rules = rules or load_rules(db)
    rows = db.query(SupplierPerformance).order_by(SupplierPerformance.supplier_id,
                                                  SupplierPerformance.observed_at).all()
    series: dict[str, list[float]] = {}
    for row in rows:
        series.setdefault(row.supplier_id, []).append(round(1 - row.on_time_rate, 6))
    return [evaluate_delay_series(supplier_id, rates, rules) for supplier_id, rates in sorted(series.items())]

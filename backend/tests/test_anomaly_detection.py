import pytest

from app.agents.monitoring_agent import scan_incidents
from app.data.seed_data import trigger_scenario
from app.models.domain_models import Incident, SupplierPerformance
from app.services.anomaly_service import detect_supplier_anomalies, evaluate_delay_series
from app.services.rules_service import RuleSet, default_rule_values


def rules(**overrides) -> RuleSet:
    values = default_rule_values()
    values.update(overrides)
    return RuleSet(values)


def test_seeded_supplier_001_is_a_critical_zscore_anomaly(seeded):
    anomalies = {a.supplier_id: a for a in detect_supplier_anomalies(seeded)}
    sup1 = anomalies["SUP-001"]
    assert sup1.is_anomaly and sup1.severity == "CRITICAL" and sup1.method == "zscore"
    assert sup1.z_score > 3 and sup1.latest_delay_rate == pytest.approx(0.32)
    assert sup1.baseline_mean == pytest.approx(0.0973, abs=1e-3) and sup1.samples == 12


def test_stable_suppliers_are_not_flagged(seeded):
    anomalies = {a.supplier_id: a for a in detect_supplier_anomalies(seeded)}
    assert not anomalies["SUP-002"].is_anomaly and not anomalies["SUP-003"].is_anomaly


def test_insufficient_history_never_creates_an_anomaly(seeded):
    sup4 = {a.supplier_id: a for a in detect_supplier_anomalies(seeded)}["SUP-004"]
    assert sup4.method == "insufficient_data" and not sup4.is_anomaly and sup4.severity == "NONE"
    assert sup4.z_score is None
    # even a huge jump is ignored when there are too few baseline samples
    assert not evaluate_delay_series("S", [0.1, 0.1, 0.9], rules()).is_anomaly
    assert evaluate_delay_series("S", [], rules()).method == "insufficient_data"
    assert evaluate_delay_series("S", [0.2], rules()).latest_delay_rate == 0.2


def test_zero_standard_deviation_uses_absolute_delta_without_dividing_by_zero():
    flat_jump = evaluate_delay_series("S", [0.1] * 8 + [0.3], rules())
    assert flat_jump.method == "flat_baseline" and flat_jump.z_score is None
    assert flat_jump.is_anomaly and flat_jump.severity == "CRITICAL"
    assert not evaluate_delay_series("S", [0.1] * 8 + [0.1], rules()).is_anomaly
    assert not evaluate_delay_series("S", [0.1] * 8 + [0.12], rules()).is_anomaly  # below min delta


def test_small_noise_and_improvements_are_not_anomalies():
    noisy = [0.10, 0.12, 0.09, 0.11, 0.10, 0.12, 0.09, 0.11]
    assert not evaluate_delay_series("S", noisy + [0.13], rules()).is_anomaly
    assert not evaluate_delay_series("S", noisy + [0.01], rules()).is_anomaly  # delay rate fell


def test_thresholds_come_from_business_rules():
    series = [0.10, 0.12, 0.09, 0.11, 0.10, 0.12, 0.09, 0.11, 0.20]
    assert evaluate_delay_series("S", series, rules()).is_anomaly
    assert not evaluate_delay_series("S", series, rules(ANOMALY_Z_THRESHOLD=50)).is_anomaly
    assert not evaluate_delay_series("S", series, rules(ANOMALY_MIN_SAMPLES=20)).is_anomaly


def test_monitoring_combines_threshold_rule_and_anomaly_evidence(seeded):
    trigger_scenario(seeded, "SCENARIO_1")
    trigger_scenario(seeded, "SCENARIO_4")
    output = scan_incidents(seeded)
    by_id = {i["incident_id"]: i for i in output.incidents}
    s1, s4 = by_id["INC-1001"], by_id["INC-1044"]
    assert s1["supplier_delay"] is True and s1["anomaly_severity"] == "CRITICAL"
    assert s4["supplier_delay"] is False and s4["anomaly_severity"] == "NONE"
    assert s1["shortage_quantity"] == 100 and s4["shortage_quantity"] == 0
    assert s1["priority_score"] > s4["priority_score"]
    assert 0 <= s1["priority_score"] <= 100
    assert all(0 <= v <= 25 for v in s1["priority_components"].values())
    evidence = seeded.get(Incident, "INC-1001").detection_evidence
    assert evidence["threshold_rule"]["breached"] and evidence["supplier_anomaly"]["severity"] == "CRITICAL"
    assert {a["supplier_id"] for a in output.supplier_anomalies if a["is_anomaly"]} == {"SUP-001"}


def test_monitoring_falls_back_to_threshold_rules_without_history(seeded):
    seeded.query(SupplierPerformance).delete()
    seeded.commit()
    trigger_scenario(seeded, "SCENARIO_1")
    incident = scan_incidents(seeded).incidents[0]
    assert incident["supplier_delay"] is True and incident["anomaly_severity"] == "NONE"

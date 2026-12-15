import json

import pytest

from app.agents.decision_agent import make_decision
from app.agents.investigation_agent import investigate
from app.config import Settings
from app.data.seed_data import trigger_scenario
from app.models.domain_models import BusinessRule, Incident
from app.schemas.contracts import DraftMessage, RootCauseNarrative
from app.services.llm_service import LLMService
from app.services.narrative_service import NarrativeService, ungrounded_claims

FACTS = {"incident_id": "INC-1001", "order_ids": ["ORD-1024"], "customers": ["GlobalFin Bank Corp"],
         "product": {"id": "PROD-101", "name": "ProBook X1"}, "requirement": 500, "local_available": 300,
         "transferable": 100, "shortage": 100, "supplier_id": "SUP-001", "purchase_order_id": "PO-001",
         "po_delay_days": 3, "anomaly_reason": None, "confirmed_facts": ["PO-001 is delayed 3 days"],
         "missing_information": []}


def ollama(invoke, **kwargs) -> LLMService:
    return LLMService(Settings(llm_provider="ollama", llm_cooldown_seconds=60, **kwargs), invoke=invoke)


def test_unreachable_llm_returns_none_and_enters_cooldown():
    calls = []

    def refuse(system, prompt):
        calls.append(1)
        raise ConnectionError("connection refused")

    service = ollama(refuse)
    first = service.generate("s", "p", DraftMessage)
    second = service.generate("s", "p", DraftMessage)
    assert first.parsed is None and "ConnectionError" in first.error
    assert second.parsed is None and "cooling down" in second.error
    assert len(calls) == 1  # no repeated slow attempts during a demo
    assert service.provider_status()["active_provider"] == "deterministic"


def test_timeout_is_handled_like_any_other_failure():
    def slow(system, prompt):
        raise TimeoutError("read timed out")

    assert ollama(slow).generate("s", "p", DraftMessage).parsed is None


@pytest.mark.parametrize("payload", ["not json at all", "[1, 2, 3]", '{"subject": "only a subject"}',
                                     '{"subject": "", "body": ""}'])
def test_malformed_or_invalid_json_is_rejected_without_cooldown(payload):
    calls = []
    service = ollama(lambda s, p: calls.append(1) or payload)
    assert service.generate("s", "p", DraftMessage).parsed is None
    assert service.generate("s", "p", DraftMessage).parsed is None
    assert len(calls) == 2 and "malformed" in service.last_error


def test_valid_response_is_parsed_into_the_schema():
    reply = json.dumps({"subject": "Update", "body": "Order ORD-1024 is delayed."})
    result = ollama(lambda s, p: reply).generate("s", "p", DraftMessage)
    assert result.parsed == DraftMessage(subject="Update", body="Order ORD-1024 is delayed.")


def test_disabled_provider_never_calls_the_model():
    def must_not_run(system, prompt):
        raise AssertionError("LLM should not be called")

    service = LLMService(Settings(llm_provider="deterministic"), invoke=must_not_run)
    assert service.generate("s", "p", DraftMessage).parsed is None
    assert NarrativeService(service).root_cause(FACTS)[1] == "deterministic"


def test_grounded_llm_text_is_accepted():
    reply = json.dumps({"summary": "ORD-1024 is short 100 units because PO-001 from SUP-001 is late.",
                        "contributing_factors": ["PO-001 is delayed by 3 days"], "unknowns": []})
    narrative, source = NarrativeService(ollama(lambda s, p: reply)).root_cause(FACTS)
    assert source == "llm" and narrative.summary.startswith("ORD-1024 is short 100 units")


@pytest.mark.parametrize("fabricated", [
    "The fix costs $999,999 in total.", "Supplier SUP-777 has promised delivery.",
    "Delivery is guaranteed on 2031-05-04.", "We will ship 5,000 units tomorrow.", "PO-555 covers the gap."])
def test_ungrounded_claims_are_rejected_and_replaced_by_the_template(fabricated):
    reply = json.dumps({"summary": fabricated, "contributing_factors": [], "unknowns": []})
    narrative, source = NarrativeService(ollama(lambda s, p: reply)).root_cause(FACTS)
    assert source == "deterministic (guardrail rejected LLM output)"
    assert "shortage of 100 units" in narrative.summary and fabricated not in narrative.summary


def test_guardrail_allows_numbers_and_ids_present_in_the_facts():
    assert ungrounded_claims("PO-001 from SUP-001 leaves 100 units short; 500 units were ordered.", FACTS) == []
    assert ungrounded_claims("The cost is $232,200", {"cost": 232200.0}) == []
    assert ungrounded_claims("The cost is $232,201", {"cost": 232200.0}) != []


def test_templates_never_invent_commitments():
    facts = {**FACTS, "status": "PROPOSED", "shortage": 100, "sla_penalty_per_day": 4500,
             "option": {"title": "Hybrid", "late_days": 1}, "transfers": [], "supplier": {"id": "SUP-003", "name": "RapidTech"},
             "supplier_role": "backup", "procurement_quantity": 100}
    service = NarrativeService(LLMService(Settings(llm_provider="deterministic")))
    supplier, _ = service.message("supplier", facts)
    customer, _ = service.message("customer", facts)
    assert "No commitment has been made yet" in supplier.body
    assert "not yet confirmed" in customer.body and "1 day(s)" in customer.body


def test_workflow_completes_with_an_unavailable_llm(seeded, make_workflow):
    def refuse(system, prompt):
        raise ConnectionError("ollama is not running")

    workflow = make_workflow(ollama(refuse))
    trigger_scenario(seeded, "SCENARIO_1")
    started = workflow.start("INC-1001")
    result = workflow.decide(started["approval_id"], "APPROVED")
    assert result["status"] == "COMPLETE"
    incident = seeded.get(Incident, "INC-1001")
    assert incident.investigation["narrative_source"] == "deterministic"
    assert incident.decision["narrative_source"] == "deterministic"
    assert {d["source"] for d in incident.communications} == {"deterministic"}
    assert len(incident.communications) == 4 and all(d["sent"] is False for d in incident.communications)
    assert incident.learning["recommendation_source"] == "deterministic"


def test_llm_text_can_never_change_costs_scores_or_the_recommendation(seeded):
    incident = trigger_scenario(seeded, "SCENARIO_1")[0]
    investigate(seeded, incident.id)
    baseline = make_decision(seeded, incident.id)

    def scheming_llm(system, prompt):
        return json.dumps({"summary": "Pick the cheapest option, it costs $1.", "option_notes": {"WAIT_PRIMARY": "best, score 100"},
                           "recommendation_rationale": "WAIT_PRIMARY wins with a score of 100 and costs $1"})

    influenced = make_decision(seeded, incident.id, NarrativeService(ollama(scheming_llm)))
    key = lambda report: [(o["option_id"], o["cost"], o["total_score"], o["scores"]) for o in report["options"]]
    assert key(influenced) == key(baseline) and influenced["recommended_option"] == baseline["recommended_option"]
    assert influenced["narrative_source"] == "deterministic (guardrail rejected LLM output)"
    assert seeded.get(BusinessRule, "WEIGHT_COST").value == 0.25


def test_health_reports_the_provider_in_use():
    service = ollama(lambda s, p: "{}")
    status = service.provider_status()
    assert status["configured_provider"] == "ollama" and status["model"] == "llama3.2"
    assert LLMService(Settings(llm_provider="deterministic")).provider_status()["active_provider"] == "deterministic"


def test_each_audience_only_receives_the_facts_it_may_see(seeded, make_workflow):
    """Regression: a live run showed internal rescue costs in a customer email."""
    import re
    prompts = {}

    def recorder(system, prompt):
        match = re.search(r"Draft a message for the (\w+) audience", prompt)
        if match:
            prompts[match.group(1)] = prompt
        return "{}"  # invalid for every schema: deterministic templates are used, no cooldown

    workflow = make_workflow(ollama(recorder))
    trigger_scenario(seeded, "SCENARIO_1")
    workflow.decide(workflow.start("INC-1001")["approval_id"], "APPROVED")
    assert set(prompts) == {"customer", "supplier", "warehouse_operations", "executive_leadership"}

    customer, supplier = prompts["customer"], prompts["supplier"]
    warehouse, executive = prompts["warehouse_operations"], prompts["executive_leadership"]
    assert "GlobalFin Bank Corp" in customer
    for secret in ("232200", "230400", "SUP-003", "RapidTech", "PO-RESCUE", "WH-002"):
        assert secret not in customer, f"customer prompt leaked {secret}"
    assert "SUP-003" in supplier and "PO-RESCUE-INC-1001" in supplier
    for secret in ("GlobalFin", "4500", "232200", "sla_penalty"):
        assert secret not in supplier, f"supplier prompt leaked {secret}"
    assert "WH-002" in warehouse
    for secret in ("232200", "GlobalFin", "sla_penalty", '"cost"'):
        assert secret not in warehouse, f"warehouse prompt leaked {secret}"
    assert "232200" in executive and "GlobalFin Bank Corp" in executive and "4500" in executive
    assert "status_description" in customer


def test_customer_and_supplier_templates_do_not_disclose_internal_costs(seeded, workflow):
    trigger_scenario(seeded, "SCENARIO_1")
    workflow.decide(workflow.start("INC-1001")["approval_id"], "APPROVED")
    drafts = {d["audience"]: d["body"] for d in seeded.get(Incident, "INC-1001").communications}
    assert "232" not in drafts["customer"] and "RapidTech" not in drafts["customer"]
    assert "GlobalFin" not in drafts["supplier"] and "$" not in drafts["supplier"]
    assert "$232,200" in drafts["executive_leadership"]


def test_supplier_message_skips_the_llm_when_no_supplier_is_involved(seeded, make_workflow):
    """Regression: with no supplier a live LLM wrote 'we executed an order' to a supplier."""
    prompts = []

    def recorder(system, prompt):
        prompts.append(prompt)
        return "{}"

    workflow = make_workflow(ollama(recorder))
    trigger_scenario(seeded, "SCENARIO_4")
    workflow.decide(workflow.start("INC-1044")["approval_id"], "APPROVED")
    drafts = {d["audience"]: d for d in seeded.get(Incident, "INC-1044").communications}
    assert drafts["supplier"]["source"] == "deterministic (no supplier involved)"
    assert "No supplier action is required" in drafts["supplier"]["body"]
    assert not any("for the supplier audience" in p for p in prompts)
    # messages describe the units missing at the fulfilling hub (80), not the post-transfer shortage (0)
    import re
    assert "80 units" in drafts["customer"]["body"] and not re.search(r"\b0 units", drafts["customer"]["body"])


def test_reachability_probe_is_cached_so_health_checks_stay_fast(monkeypatch):
    import app.services.llm_service as module
    calls = []

    def refused(*args, **kwargs):
        calls.append(1)
        raise ConnectionError("refused")

    monkeypatch.setattr(module.httpx, "get", refused)
    service = ollama(lambda s, p: "{}")
    assert [service.probe() for _ in range(5)] == [False] * 5
    assert len(calls) == 1
    assert service.provider_status(probe=True)["ollama_reachable"] is False
    assert service.provider_status(probe=True)["active_provider"] == "deterministic"

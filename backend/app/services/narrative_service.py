"""Turns verified facts into language. Python supplies every number and ID; the LLM only
words them, and any output that mentions a figure, ID or date not present in the facts is
discarded in favour of the deterministic template."""
import json
import logging
import re
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from app.schemas.contracts import DraftMessage, PreventionNarrative, RootCauseNarrative, TradeoffNarrative
from app.services.llm_service import LLMService, get_llm_service

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

SYSTEM_PROMPT = (
    "You are an operations analyst writing for a supply-chain rescue team. Use ONLY the facts in the JSON "
    "provided. Never calculate, estimate or invent numbers, prices, dates, record IDs, inventory quantities "
    "or supplier commitments. If something is not in the facts, say it is unknown. Do not promise delivery "
    "dates. Write plain business English for the stated audience and use the status_description fields to say what "
    "has actually happened. Respond with a single JSON object with exactly these keys: {keys}."
)
ID_PATTERN = re.compile(r"\b(?:PO|SUP|ORD|WH|PROD|INC|GRP|APR|HIST|DLV)-[A-Z0-9][A-Z0-9-]*")
MONEY_PATTERN = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)")
UNITS_PATTERN = re.compile(r"(\d[\d,]*)\s+units?\b")
DATE_PATTERN = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def _numbers(value, found: set[float]) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        found.update({float(value), round(float(value), 2), float(round(value))})
    elif isinstance(value, dict):
        for item in value.values():
            _numbers(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _numbers(item, found)
    elif isinstance(value, str):
        found.update(float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", value))


def _strings(model: BaseModel) -> str:
    return json.dumps(model.model_dump(), default=str)


def ungrounded_claims(text: str, facts: dict) -> list[str]:
    """Return IDs, dollar amounts, unit counts and dates in `text` that the facts do not contain."""
    facts_json = json.dumps(facts, default=str)
    allowed_numbers: set[float] = set()
    _numbers(facts, allowed_numbers)
    problems = [f"id {token}" for token in set(ID_PATTERN.findall(text)) if token not in facts_json]
    problems += [f"date {token}" for token in set(DATE_PATTERN.findall(text)) if token not in facts_json]
    # a small integer in the facts (a day count, a score) must not vouch for a dollar amount
    allowed_money = {n for n in allowed_numbers if n >= 10 or n != int(n)}
    for pattern, label, allowed in ((MONEY_PATTERN, "amount $", allowed_money), (UNITS_PATTERN, "quantity ", allowed_numbers)):
        for raw in pattern.findall(text):
            number = float(raw.replace(",", ""))
            if not any(abs(number - candidate) <= 0.5 for candidate in allowed):
                problems.append(f"{label}{raw}")
    return problems


def _money(value: float) -> str:
    return f"${value:,.0f}"


class NarrativeService:
    def __init__(self, llm: LLMService | None = None) -> None:
        self.llm = llm or get_llm_service()

    def _generate(self, kind: str, facts: dict, schema: type[T], fallback: Callable[[dict], T]) -> tuple[T, str]:
        system = SYSTEM_PROMPT.format(keys=", ".join(schema.model_fields))
        prompt = f"Task: {kind}\nFacts (JSON):\n{json.dumps(facts, default=str, indent=1)}"
        result = self.llm.generate(system, prompt, schema)
        if result.parsed is not None:
            problems = ungrounded_claims(_strings(result.parsed), facts)
            if not problems:
                return result.parsed, "llm"
            logger.warning("LLM output for %s rejected by guardrail: %s", kind, problems)
            return fallback(facts), "deterministic (guardrail rejected LLM output)"
        return fallback(facts), "deterministic"

    # -- public API ----------------------------------------------------------
    def root_cause(self, facts: dict) -> tuple[RootCauseNarrative, str]:
        return self._generate("Explain the root cause of this supply disruption", facts,
                              RootCauseNarrative, _root_cause_template)

    def tradeoffs(self, facts: dict) -> tuple[TradeoffNarrative, str]:
        return self._generate("Compare the recovery options and explain the recommendation", facts,
                              TradeoffNarrative, _tradeoff_template)

    def message(self, audience: str, facts: dict) -> tuple[DraftMessage, str]:
        facts = {**facts, "audience": audience}
        if audience == "supplier" and facts.get("supplier_role") == "none":
            return _message_template(audience, facts), "deterministic (no supplier involved)"  # nothing to word
        return self._generate(f"Draft a message for the {audience} audience. Do not commit to dates or prices "
                              f"that are not in the facts", facts, DraftMessage,
                              lambda f: _message_template(audience, f))

    def prevention(self, facts: dict) -> tuple[PreventionNarrative, str]:
        return self._generate("Reword these prevention recommendations for management", facts,
                              PreventionNarrative, lambda f: PreventionNarrative(
                                  recommendations=list(f.get("python_recommendations", []))))


# ----- deterministic templates --------------------------------------------
def _root_cause_template(f: dict) -> RootCauseNarrative:
    product = f["product"]
    summary = (f"{', '.join(f['order_ids'])} require {f['requirement']} units of {product['name']} ({product['id']}). "
               f"{f['local_available']} units are available at the fulfilling hub and {f['transferable']} more can be "
               f"transferred, leaving a shortage of {f['shortage']} units.")
    factors = []
    if f.get("purchase_order_id"):
        factors.append(f"{f['purchase_order_id']} from {f.get('supplier_id')} is delayed by {f.get('po_delay_days')} days.")
    if f.get("anomaly_reason"):
        factors.append(f"Supplier performance anomaly: {f['anomaly_reason']}.")
    if not factors:
        factors.append("Stock on hand and transferable across hubs does not cover the order requirement.")
    unknowns = list(f.get("missing_information", []))
    if f.get("purchase_order_id"):
        unknowns.append("The supplier's confirmed recovery date is unknown.")
    return RootCauseNarrative(summary=summary, contributing_factors=factors, unknowns=unknowns)


def _tradeoff_template(f: dict) -> TradeoffNarrative:
    options = f["options"]
    feasible = [o for o in options if o["feasible"]]
    winner = next((o for o in options if o["option_id"] == f.get("recommended_option")), None)
    notes = {}
    for o in options:
        base = (f"Total modelled cost {_money(o['cost'])}, completes in {o['delivery_days']} day(s), "
                f"score {o['total_score']:.1f}.")
        notes[o["option_id"]] = base if o["feasible"] else f"Not feasible. {o.get('infeasible_reason', '')}".strip()
    if winner is None:
        return TradeoffNarrative(summary=f"{len(options)} option(s) evaluated; none is feasible.",
                                 option_notes=notes,
                                 recommendation_rationale="No feasible recovery option exists, so the incident is escalated.")
    summary = (f"{len(options)} option(s) evaluated, {len(feasible)} feasible. Recommended: {winner['title']} "
               f"(score {winner['total_score']:.1f}).")
    rationale = " ".join(f.get("winning_reasons", [])) or "It achieved the highest weighted score."
    proof = f.get("expedite_vs_penalty")
    if proof:
        rationale += f" {proof['verdict']}"
    return TradeoffNarrative(summary=summary, option_notes=notes, recommendation_rationale=rationale)


def _delivery_line(f: dict) -> str:
    late = f.get("option", {}).get("late_days", 0)
    if f["status"] == "ESCALATED":
        return "No feasible recovery plan exists at present."
    if late and late > 0:
        return f"The current plan may deliver about {late} day(s) after the committed date; revised timing is not yet confirmed."
    return "The plan is designed to meet the committed delivery date; this is not yet a confirmed delivery commitment."


def _message_template(audience: str, f: dict) -> DraftMessage:
    orders = ", ".join(f["order_ids"])
    product = f["product"]["name"]
    option = f.get("option", {})
    legs = f.get("transfers", [])
    if audience == "customer":
        if f["status"] == "ESCALATED":
            body = (f"Dear {', '.join(f['customers'])}, we cannot currently fulfil {orders} ({f['shortage']} units of "
                    f"{product} short). We have escalated to executive leadership and will review an SLA service credit "
                    f"under your agreement ({_money(f['sla_penalty_per_day'])} per day). We will contact you with next steps.")
        else:
            body = (f"Dear {', '.join(f['customers'])}, we are working to resolve a supply disruption affecting {orders} "
                    f"({f['shortage']} units of {product} were short). A recovery plan is in progress. "
                    f"{_delivery_line(f)}")
        return DraftMessage(subject=f"Update on your order {orders}", body=body)
    if audience == "supplier":
        supplier = f.get("supplier") or {}
        if f.get("supplier_role") == "none":
            body = f"No supplier action is required for {orders}; the shortage is covered without new procurement."
        elif f.get("supplier_role") == "backup":
            body = (f"Hello {supplier.get('name', supplier.get('id', 'team'))}, we would like to confirm availability and "
                    f"lead time for {f.get('procurement_quantity', f['shortage'])} units of {product} for {orders}. "
                    f"Please reply with your confirmed quantity and delivery timing. No commitment has been made yet.")
        else:
            body = (f"Hello {supplier.get('name', supplier.get('id', 'team'))}, purchase order {f.get('purchase_order_id')} "
                    f"is delayed and is affecting {orders}. Please provide an updated delivery date and the reason for the delay.")
        return DraftMessage(subject=f"Supply notice for {product}", body=body)
    if audience == "warehouse_operations":
        if legs:
            lines = "; ".join(f"move {leg['quantity']} units from {leg['source']} to {leg['destination']}" for leg in legs)
            body = f"Transfer manifest for {orders}: {lines}. Reserve the received stock for the affected order(s) in priority order."
        else:
            body = f"No inter-warehouse transfer is required for {orders}. Prepare allocated {product} stock for picking at the fulfilling hub."
        return DraftMessage(subject=f"Picking and transfer instruction for {orders}", body=body)
    exposure = f["sla_penalty_per_day"]
    cost = f"Modelled total cost {_money(option['total_cost'])}. " if option.get("total_cost") is not None else ""
    body = (f"Incident {f['incident_id']} affects {orders} ({', '.join(f['customers'])}): {f['shortage']} units of {product} short. "
            f"SLA exposure is {_money(exposure)} per day. Status: {f['status']}. Plan: {option.get('title', 'none feasible')}. "
            f"{cost}{_delivery_line(f)}")
    return DraftMessage(subject=f"Business rescue summary: {f['incident_id']}", body=body)

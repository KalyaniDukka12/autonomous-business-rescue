"""Business Rescue dashboard (Streamlit). Run with:  streamlit run frontend/streamlit_app.py
The dashboard only displays data returned by the FastAPI backend and sends user decisions to it."""
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_client import ApiClient, ApiError  # noqa: E402

st.set_page_config(page_title="Autonomous Business Rescue", page_icon="🛟", layout="wide")

SCENARIOS = {"SCENARIO_1": "1 · VIP laptop order (hybrid rescue)", "SCENARIO_2": "2 · Cross-incident cascade",
             "SCENARIO_3": "3 · Expedite vs SLA penalty", "SCENARIO_4": "4 · Warehouse rebalancing",
             "SCENARIO_5": "5 · Global stockout (escalation)"}
PAGES = ["Overview", "Incidents", "Investigation", "Decision comparison", "Human approval", "Execution",
         "Communication", "Audit & learning"]
CRITERIA = ["cost_efficiency", "delivery_feasibility", "supplier_reliability", "customer_impact", "operational_risk"]


def api() -> ApiClient:
    if "api" not in st.session_state:
        st.session_state["api"] = ApiClient(os.getenv("BUSINESS_RESCUE_API", "http://localhost:8000"))
    return st.session_state["api"]


def money(value) -> str:
    return "–" if value is None else f"${value:,.0f}"


def call(fn, *args, **kwargs):
    """Run an API call; show errors in the UI instead of crashing the page."""
    try:
        return fn(*args, **kwargs)
    except ApiError as exc:
        st.error(f"{exc.message}  ({exc.code})")
        return None


def sidebar() -> str:
    st.sidebar.title("🛟 Business Rescue")
    page = st.sidebar.radio("View", PAGES, key="page")
    health = call(api().health)
    if health:
        llm = health["llm"]
        st.sidebar.caption(f"API ✅ · LLM: **{llm['active_provider']}** ({llm['configured_provider']} configured)")
    st.sidebar.divider()
    st.sidebar.subheader("Demo data")
    for scenario_id, label in SCENARIOS.items():
        if st.sidebar.button(f"Trigger {label}", key=f"trigger_{scenario_id}"):
            if call(api().trigger, scenario_id):
                st.rerun()
    if st.sidebar.button("Scan for disruptions", key="scan"):
        result = call(api().scan)
        if result is not None:
            st.sidebar.success(f"Scanned {len(result['incidents'])} new incident(s)")
    if st.sidebar.button("Reset demo data", key="reset"):
        if call(api().reset):
            st.session_state.pop("incident_id", None)
            st.rerun()
    return page


def incident_picker():
    rows, _ = call(api().incidents) or ([], 0)
    if not rows:
        st.info("No incidents yet. Use **Trigger** in the sidebar to inject a demo scenario.")
        return None
    ids = [r["id"] for r in rows]
    current = st.session_state.get("incident_id", ids[0])
    chosen = st.selectbox("Incident", ids, index=ids.index(current) if current in ids else 0, key="incident_select")
    st.session_state["incident_id"] = chosen
    return call(api().incident, chosen)


def page_overview():
    st.header("Overview")
    summary = call(api().summary)
    if not summary:
        return
    cols = st.columns(4)
    cols[0].metric("Total incidents", summary["total_incidents"])
    cols[1].metric("Open incidents", summary["open_incidents"])
    cols[2].metric("Pending approvals", summary["pending_approvals"])
    cols[3].metric("Resolved", summary["resolved_count"])
    cols = st.columns(4)
    cols[0].metric("Escalated", summary["escalated_count"])
    cols[1].metric("Financial exposure / day", money(summary["total_financial_exposure"]))
    cols[2].metric("High-priority disruptions", summary["high_priority_count"])
    cols[3].metric("Avg rescue priority", summary["average_rescue_priority_score"])
    left, right = st.columns(2)
    with left:
        st.subheader("Supplier reliability")
        reliability = pd.DataFrame(summary["supplier_reliability"]).set_index("supplier_id")[["score"]]
        st.bar_chart(reliability)
    with right:
        st.subheader("Recent agent activity")
        timeline = pd.DataFrame(summary["recent_agent_timeline"])
        if not timeline.empty:
            st.dataframe(timeline[["created_at", "agent", "action", "incident_id"]], hide_index=True)


def page_incidents():
    st.header("Incident management")
    rows, total = call(api().incidents) or ([], 0)
    if rows:
        table = pd.DataFrame(rows)[["id", "status", "severity", "priority_score", "customer_name", "product_name",
                                    "supplier_name", "shortage_quantity", "group_id"]]
        st.dataframe(table, hide_index=True)
    incident = incident_picker()
    if not incident:
        return
    st.subheader(f"{incident['id']} · {incident['title']}")
    cols = st.columns(4)
    cols[0].metric("Status", incident["status"])
    cols[1].metric("Priority score", incident["priority_score"])
    cols[2].metric("Shortage (units)", incident["shortage_quantity"] if incident["shortage_quantity"] is not None else "–")
    cols[3].metric("Group", incident["group_id"] or "–")
    st.write(f"**Product:** {incident['product_name']} · **Supplier:** {incident['supplier_name'] or 'none linked'} "
             f"· **Purchase order:** {incident['purchase_order_id'] or '–'}")
    st.markdown("**Affected customer orders**")
    st.dataframe(pd.DataFrame(incident["orders"]), hide_index=True)
    evidence = incident.get("detection_evidence") or {}
    if evidence.get("priority_components"):
        st.markdown("**Priority score breakdown** (each component 0–25)")
        st.bar_chart(pd.Series(evidence["priority_components"]))
    anomaly = evidence.get("supplier_anomaly")
    if anomaly and anomaly["is_anomaly"]:
        st.warning(f"Supplier anomaly ({anomaly['severity']}): {anomaly['reason']}")
    if incident["group_id"]:
        links = call(api().cross_links, incident["id"])
        if links:
            st.info("Grouped because: " + "; ".join(r["detail"] for r in links["rationale"]))
    left, right = st.columns(2)
    if left.button("▶ Run rescue workflow", key="run"):
        if call(api().run, incident["id"]) is not None:
            st.rerun()
    if right.button("↻ Restart workflow", key="restart"):
        if call(api().run, incident["id"], True) is not None:
            st.rerun()


def page_investigation():
    st.header("Investigation")
    incident = incident_picker()
    report = incident and incident.get("investigation")
    if not report:
        st.info("Run the rescue workflow for this incident to generate an investigation.")
        return
    narrative = report.get("root_cause_narrative") or {}
    st.subheader("Root cause")
    st.write(narrative.get("summary", ""))
    st.caption(f"Explanation source: {report['narrative_source']} · confidence {report['confidence']:.0%}")
    st.progress(report["confidence"])
    for factor in narrative.get("contributing_factors", []):
        st.write(f"• {factor}")
    facts, inferences, unknowns = st.columns(3)
    with facts:
        st.markdown("#### ✅ Confirmed facts")
        for item in report["confirmed_facts"]:
            st.write(f"• {item}")
    with inferences:
        st.markdown("#### 🧠 Inferences")
        for item in report["inferred_conclusions"]:
            st.write(f"• {item}")
    with unknowns:
        st.markdown("#### ❓ Unknown / unverified")
        for item in report["missing_information"] + report["unverified_assumptions"]:
            st.write(f"• {item}")
    st.markdown("**Shortage calculation (one consistent inventory snapshot)**")
    assessment = report["shortage_assessment"]
    st.dataframe(pd.DataFrame([{k: v for k, v in assessment.items() if k != "transfer_legs"}]), hide_index=True)
    st.markdown("**Evidence records**")
    st.dataframe(pd.DataFrame(report["evidence"]), hide_index=True)


def page_decision():
    st.header("Decision comparison")
    incident = incident_picker()
    decision = incident and incident.get("decision")
    if not decision:
        st.info("No decision yet. Run the rescue workflow first.")
        return
    if decision["escalation_required"]:
        st.error(f"Escalation required: {decision['escalation_reason']}")
    options = decision["options"]
    if options:
        recommended = decision["recommended_option"]
        st.success(f"Recommended: **{recommended}**")
        for reason in decision["winning_reasons"]:
            st.write(f"• {reason}")
        if decision.get("cost_warning"):
            st.warning(decision["cost_warning"])
        rows = []
        for o in options:
            row = {"option": ("⭐ " if o["option_id"] == recommended else "") + o["option_id"], "strategy": o["strategy"],
                   "total cost": o["cost"], "delivery days": o["delivery_days"], "late days": o["late_days"],
                   "feasible": o["feasible"], "supplier reliability": f"{o['reliability']:.0%}",
                   "risk points": o["risk_points"], "final score": o["total_score"]}
            row.update({k.replace("_", " "): o["scores"][k] for k in CRITERIA})
            rows.append(row)
        st.dataframe(pd.DataFrame(rows), hide_index=True)
        st.bar_chart(pd.DataFrame({"final score": {o["option_id"]: o["total_score"] for o in options}}))
        weights = decision["weights"]
        st.caption("Weights (" + decision["weights_source"] + "): "
                   + ", ".join(f"{k.replace('_', ' ')} {v:.0%}" for k, v in weights.items()))
        notes = decision["tradeoff_narrative"]
        st.markdown("**Trade-off explanation** · source: " + decision["narrative_source"])
        st.write(notes["summary"])
        for option_id, note in notes["option_notes"].items():
            st.write(f"• **{option_id}**: {note}")
    proof = decision.get("expedite_vs_penalty")
    if proof:
        st.markdown("**Expedite vs SLA penalty (arithmetic proof)**")
        st.info(proof["verdict"])
    for skipped in decision["strategies_not_generated"]:
        st.caption(f"Not generated — {skipped['strategy']}: {skipped['reason']}")
    for excluded in decision["excluded_options"]:
        st.caption(f"Excluded — {excluded['option_id']}: {excluded['reason']}")


def page_approval():
    st.header("Human approval")
    incident = incident_picker()
    if not incident:
        return
    status = incident["workflow"]
    cols = st.columns(3)
    cols[0].metric("Workflow", status["status"])
    cols[1].metric("Waiting for approval", "yes" if status["paused_for_approval"] else "no")
    cols[2].metric("Rejections", status["rejection_count"])
    pending_id = status["pending_approval_id"]
    if pending_id:
        approval = call(api().approvals, "PENDING") or []
        current = next((a for a in approval if a["id"] == pending_id), None)
        if current:
            snapshot = current["option_snapshot"]
            st.subheader(f"Proposed: {snapshot['title']}")
            st.write(snapshot["description"])
            st.write(f"Estimated cost **{money(snapshot['cost'])}** · late days {snapshot['late_days']} · "
                     f"score {snapshot['total_score']}")
            notes = st.text_input("Reviewer notes / rejection reason", key="reviewer_notes")
            approve_col, reject_col = st.columns(2)
            if approve_col.button("✅ Approve and resume workflow", key="approve"):
                if call(api().approve, pending_id, notes) is not None:
                    st.rerun()
            if reject_col.button("❌ Reject", key="reject"):
                if len(notes.strip()) < 3:
                    st.error("Enter a rejection reason of at least 3 characters.")
                elif call(api().reject, pending_id, notes) is not None:
                    st.rerun()
    else:
        st.info("No approval is pending for this incident.")
    st.subheader("Approval history")
    if status["approval_history"]:
        st.dataframe(pd.DataFrame(status["approval_history"]), hide_index=True)
    st.subheader("Workflow timeline")
    if status["timeline"]:
        st.dataframe(pd.DataFrame(status["timeline"]), hide_index=True)


def page_execution():
    st.header("Execution (simulated)")
    incident = incident_picker()
    if not incident:
        return
    runs = (call(api().execution, incident["id"]) or {"runs": []})["runs"]
    if not runs:
        st.info("Nothing has been executed. Approve a plan to execute it.")
        return
    for run in runs:
        st.subheader(f"{run['id']} · {run['status']}")
        if run["error"]:
            st.error(run["error"])
        st.caption("Simulation only: no real purchase orders, shipments or emails are produced.")
        st.markdown("**Simulated purchase orders**")
        st.dataframe(pd.DataFrame(run["purchase_orders"]), hide_index=True)
        st.markdown("**Inventory transfers**")
        st.dataframe(pd.DataFrame(run["transfers"]), hide_index=True)
        st.markdown("**Stock reservations**")
        st.dataframe(pd.DataFrame(run["reservations"]), hide_index=True)
        st.markdown("**Steps**")
        st.dataframe(pd.DataFrame(run["steps"]), hide_index=True)


def page_communication():
    st.header("Stakeholder communication drafts")
    incident = incident_picker()
    drafts = incident and incident.get("communications")
    if not drafts:
        st.info("Drafts are created after execution or escalation.")
        return
    st.caption("Drafts are for review only. Nothing is ever sent.")
    for draft in drafts:
        audience = draft["audience"]
        with st.expander(f"{audience.replace('_', ' ').title()} · {draft['status']} · source: {draft['source']}"):
            subject = st.text_input("Subject", draft["subject"], key=f"subject_{audience}")
            body = st.text_area("Message", draft["body"], height=160, key=f"body_{audience}")
            save, review = st.columns(2)
            if save.button("Save edit", key=f"save_{audience}"):
                if call(api().edit_draft, incident["id"], audience, subject, body, False) is not None:
                    st.rerun()
            if review.button("Mark as reviewed", key=f"review_{audience}"):
                if call(api().edit_draft, incident["id"], audience, subject, body, True) is not None:
                    st.rerun()


def page_audit():
    st.header("Audit trail & learning")
    incident = incident_picker()
    if not incident:
        return
    st.subheader("Incident timeline")
    logs = call(api().audit, incident["id"]) or []
    if logs:
        st.dataframe(pd.DataFrame(logs)[["created_at", "agent", "action", "details"]], hide_index=True)
    learning = incident.get("learning")
    if learning:
        st.subheader("Similar historical incidents")
        if learning["similar_incidents"]:
            st.dataframe(pd.DataFrame(learning["similar_incidents"])[
                ["history_id", "similarity", "supplier_id", "strategy", "estimated_cost", "actual_cost", "summary"]],
                hide_index=True)
        else:
            st.caption("No sufficiently similar past incident was found.")
        st.subheader("Prevention recommendations")
        for rec in learning["recommendations"]:
            st.write(f"• {rec}")
        st.caption(f"Wording source: {learning['recommendation_source']} · business rules modified: "
                   f"{learning['rules_modified']}")
        recorded = learning["recorded"]
        st.write(f"Recorded outcome — strategy **{recorded['strategy']}**, estimated {money(recorded['estimated_cost'])}, "
                 f"actual {money(recorded['actual_cost'])}, resolution {recorded['resolution_hours']} h")
    st.subheader("Supplier patterns")
    insights = call(api().insights)
    if insights:
        st.dataframe(pd.DataFrame(insights["supplier_patterns"]), hide_index=True)


PAGE_FUNCTIONS = {"Overview": page_overview, "Incidents": page_incidents, "Investigation": page_investigation,
                  "Decision comparison": page_decision, "Human approval": page_approval, "Execution": page_execution,
                  "Communication": page_communication, "Audit & learning": page_audit}

PAGE_FUNCTIONS[sidebar()]()

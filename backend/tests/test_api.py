from fastapi.testclient import TestClient

from app.main import create_app

B = "/api/v1"


def trigger_and_run(client, scenario_id, incident_id):
    assert client.post(f"{B}/data/trigger-scenario/{scenario_id}").status_code == 200
    run = client.post(f"{B}/incidents/{incident_id}/run")
    assert run.status_code == 200, run.text
    return run.json()


def test_health_reports_database_workflow_store_and_llm_mode(client):
    body = client.get(f"{B}/health").json()
    assert body["status"] == "ok" and body["database"] == "ok" and body["workflow_store"] == "sqlite-checkpointer"
    assert body["llm"]["configured_provider"] == "deterministic" and body["llm"]["active_provider"] == "deterministic"
    assert client.get(f"{B}/health").headers["X-Request-ID"]


def test_errors_share_one_json_shape_with_request_id(client):
    for response, status, code in [
        (client.get(f"{B}/incidents/INC-9999"), 404, "not_found"),
        (client.post(f"{B}/incidents/INC-9999/run"), 404, "not_found"),
        (client.get(f"{B}/incidents/INC-9999/workflow"), 404, "not_found"),
        (client.get(f"{B}/incidents/INC-9999/cross-links"), 404, "not_found"),
        (client.get(f"{B}/data/not_a_table"), 404, "not_found"),
        (client.post(f"{B}/data/trigger-scenario/SCENARIO_99"), 404, "not_found"),
        (client.post(f"{B}/approvals/APR-NOPE/decide", json={"decision": "APPROVED"}), 404, "not_found"),
    ]:
        body = response.json()
        assert response.status_code == status and body["code"] == code and body["detail"] and body["request_id"], body


def test_request_validation_returns_field_level_422(client):
    bad_whatif = client.post(f"{B}/simulation/what-if", json={"product_id": "PROD-101", "shortage_quantity": -5})
    assert bad_whatif.status_code == 422 and bad_whatif.json()["code"] == "validation_error"
    assert bad_whatif.json()["details"]["errors"][0]["field"].endswith("shortage_quantity")
    assert client.post(f"{B}/simulation/what-if", json={"product_id": "PROD-108", "shortage_quantity": 5,
                                                         "supplier_id": "SUP-002"}).status_code == 422
    assert client.post(f"{B}/simulation/what-if", json={"product_id": "NOPE", "shortage_quantity": 5}).status_code == 404
    assert client.post(f"{B}/approvals/APR-X/decide", json={"decision": "MAYBE"}).status_code == 422
    assert client.get(f"{B}/incidents?limit=0").status_code == 422
    assert client.get(f"{B}/incidents?limit=1000").status_code == 422
    assert client.get(f"{B}/audit-logs?order=sideways").status_code == 422


def test_unexpected_errors_become_safe_500_responses(app_paths):
    app = create_app(*app_paths)

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internals")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom")
    assert response.status_code == 500 and response.json()["code"] == "internal_error"
    assert "secret internals" not in response.text


def test_incident_listing_filters_and_pagination(client):
    for scenario in ("SCENARIO_1", "SCENARIO_2", "SCENARIO_3", "SCENARIO_4", "SCENARIO_5"):
        client.post(f"{B}/data/trigger-scenario/{scenario}")
    page = client.get(f"{B}/incidents?limit=3&offset=0")
    assert len(page.json()) == 3 and page.headers["X-Total-Count"] == "7"
    assert len(client.get(f"{B}/incidents?limit=3&offset=6").json()) == 1
    assert {i["id"] for i in client.get(f"{B}/incidents?severity=critical").json()} == {"INC-1001", "INC-1045"}
    assert [i["id"] for i in client.get(f"{B}/incidents?type=scenario_2").json()] == ["INC-1002", "INC-1003", "INC-1004"]
    assert len(client.get(f"{B}/incidents?supplier_id=SUP-001").json()) == 5
    row = client.get(f"{B}/incidents").json()[0]
    assert row["customer_name"] == "GlobalFin Bank Corp" and row["product_name"].startswith("ProBook") and row["supplier_name"]
    history = client.get(f"{B}/knowledge/history?limit=2")
    assert len(history.json()) == 2 and int(history.headers["X-Total-Count"]) >= 8
    assert all(r["supplier_id"] == "SUP-001" for r in client.get(f"{B}/knowledge/history?supplier_id=SUP-001").json())


def test_full_http_lifecycle_for_the_flagship_scenario(client):
    run = trigger_and_run(client, "SCENARIO_1", "INC-1001")
    assert run["status"] == "AWAITING_APPROVAL" and run["paused_for_approval"] and run["approval_id"]
    scan = client.post(f"{B}/incidents/scan").json()
    assert scan["supplier_anomalies"] and scan["incidents"] == []   # already investigated, nothing new to detect

    detail = client.get(f"{B}/incidents/INC-1001").json()
    assert detail["status"] == "AWAITING_APPROVAL" and detail["shortage_quantity"] == 100
    assert detail["investigation"]["root_cause_narrative"]["summary"] and detail["investigation"]["evidence"]
    assert detail["orders"][0]["order_id"] == "ORD-1024" and detail["workflow"]["paused_for_approval"]
    pending = client.get(f"{B}/approvals?status=pending").json()
    assert [a["id"] for a in pending] == [run["approval_id"]]
    assert client.get(f"{B}/approvals/{run['approval_id']}").json()["option_snapshot"]["strategy"] == "HYBRID_TRANSFER_SUPPLIER"

    decided = client.post(f"{B}/approvals/{run['approval_id']}/approve", json={"reviewer_notes": "approved"})
    assert decided.status_code == 200 and decided.json()["status"] == "COMPLETE"
    again = client.post(f"{B}/approvals/{run['approval_id']}/decide", json={"decision": "APPROVED"})
    assert again.status_code == 409 and again.json()["code"] == "conflict"

    execution = client.get(f"{B}/incidents/INC-1001/execution").json()["runs"][0]
    assert execution["status"] == "COMPLETED" and execution["transfers"][0]["quantity"] == 100
    assert execution["purchase_orders"][0]["id"] == "PO-RESCUE-INC-1001" and execution["reservations"][0]["quantity"] == 400

    actions = [a["action"] for a in client.get(f"{B}/audit-logs?incident_id=INC-1001&order=asc").json()]
    assert actions.index("OPTIONS_SCORED") < actions.index("APPROVAL_DECIDED") < actions.index("ACTION_EXECUTED") \
        < actions.index("DRAFTS_CREATED") < actions.index("LESSONS_RECORDED")
    summary = client.get(f"{B}/dashboard/summary").json()
    assert summary["total_incidents"] == 1 and summary["resolved_count"] == 1 and summary["pending_approvals"] == 0
    assert summary["open_incidents"] == 0 and summary["total_financial_exposure"] == 0
    assert client.get(f"{B}/incidents/INC-1001/workflow").json()["status"] == "COMPLETE"
    assert client.get(f"{B}/knowledge/history").json()[0]["id"] == "HIST-INC-1001"


def test_reject_endpoint_requires_a_reason_and_triggers_reevaluation(client):
    run = trigger_and_run(client, "SCENARIO_1", "INC-1001")
    assert client.post(f"{B}/approvals/{run['approval_id']}/reject", json={"reason": ""}).status_code == 422
    assert client.post(f"{B}/approvals/{run['approval_id']}/decide", json={"decision": "REJECTED"}).status_code == 422
    rejected = client.post(f"{B}/approvals/{run['approval_id']}/reject", json={"reason": "cost is too high"})
    body = rejected.json()
    assert rejected.status_code == 200 and body["status"] == "AWAITING_APPROVAL" and body["next_approval_id"]
    workflow = client.get(f"{B}/incidents/INC-1001/workflow").json()
    assert [h["status"] for h in workflow["approval_history"]] == ["REJECTED", "PENDING"]
    assert workflow["approval_history"][0]["reviewer_notes"] == "cost is too high"
    assert workflow["pending_approval_id"] == body["next_approval_id"] and workflow["rejection_count"] == 1


def test_pending_approval_survives_an_application_restart(app_paths):
    with TestClient(create_app(*app_paths), raise_server_exceptions=False) as before_restart:
        run = trigger_and_run(before_restart, "SCENARIO_1", "INC-1001")
    with TestClient(create_app(*app_paths), raise_server_exceptions=False) as after_restart:
        assert after_restart.get(f"{B}/incidents/INC-1001/workflow").json()["pending_approval_id"] == run["approval_id"]
        again = after_restart.post(f"{B}/incidents/INC-1001/run").json()
        assert again["resumed_existing"] is True and again["approval_id"] == run["approval_id"]
        decided = after_restart.post(f"{B}/approvals/{run['approval_id']}/approve", json={})
        assert decided.status_code == 200 and decided.json()["status"] == "COMPLETE"
        assert after_restart.get(f"{B}/incidents/INC-1001").json()["status"] == "EXECUTED"


def test_data_reset_works_on_a_brand_new_checkpoint_store(client):
    """Regression: the checkpoint tables did not exist until the first workflow ran."""
    reset = client.post(f"{B}/data/reset")
    assert reset.status_code == 200 and reset.json()["workflow_threads_purged"] == 0


def test_data_reset_clears_workflow_state_so_scenarios_can_be_rerun(client):
    first = trigger_and_run(client, "SCENARIO_1", "INC-1001")
    reset = client.post(f"{B}/data/reset").json()
    assert reset["status"] == "reset" and reset["workflow_threads_purged"] == 1 and reset["validation"]["valid"]
    second = trigger_and_run(client, "SCENARIO_1", "INC-1001")
    assert second["resumed_existing"] is False and second["approval_id"] != first["approval_id"]
    assert client.post(f"{B}/approvals/{first['approval_id']}/approve", json={}).status_code == 404


def test_consolidated_scenario_over_http(client):
    run = trigger_and_run(client, "SCENARIO_2", "INC-1004")
    assert run["plan_owner_incident_id"] == "INC-1002" and run["group_id"] == "GRP-01"
    links = client.get(f"{B}/incidents/INC-1003/cross-links").json()
    assert links["group_id"] == "GRP-01" and links["incident_ids"] == ["INC-1002", "INC-1003", "INC-1004"]
    assert {r["signal"] for r in links["rationale"]} == {"shared_purchase_order", "same_supplier_and_product"}
    assert client.post(f"{B}/approvals/{run['approval_id']}/approve", json={}).status_code == 200
    rows = client.get(f"{B}/data/purchase_orders").json()["rows"]
    assert [r["id"] for r in rows if r["purpose"] == "RESCUE"] == ["PO-RESCUE-GRP-01"]
    assert all(client.get(f"{B}/incidents/{i}").json()["status"] == "EXECUTED" for i in ("INC-1002", "INC-1003", "INC-1004"))


def test_draft_communications_can_be_edited_and_reviewed_but_are_never_sent(client):
    run = trigger_and_run(client, "SCENARIO_4", "INC-1044")
    client.post(f"{B}/approvals/{run['approval_id']}/approve", json={})
    drafts = client.get(f"{B}/incidents/INC-1044").json()["communications"]
    assert [d["audience"] for d in drafts] == ["customer", "supplier", "warehouse_operations", "executive_leadership"]
    edit = client.put(f"{B}/incidents/INC-1044/communications/customer",
                      json={"subject": "Your order", "body": "Edited text for the customer.", "reviewed": True})
    assert edit.status_code == 200 and edit.json()["status"] == "REVIEWED" and edit.json()["edited"] is True
    saved = {d["audience"]: d for d in client.get(f"{B}/incidents/INC-1044").json()["communications"]}
    assert saved["customer"]["body"] == "Edited text for the customer." and saved["supplier"]["edited"] is False
    assert all(d["sent"] is False for d in saved.values())
    assert client.put(f"{B}/incidents/INC-1044/communications/customer", json={"subject": "x", "body": " "}).status_code == 422
    assert client.put(f"{B}/incidents/INC-1044/communications/press", json={"subject": "x", "body": "y"}).status_code == 404


def test_decision_weight_settings_are_validated_and_applied(client):
    current = client.get(f"{B}/settings/decision-weights").json()
    assert current["total"] == 1.0 and current["weights"]["cost_efficiency"] == 0.25
    bad = {**current["weights"], "cost_efficiency": 0.6}
    assert client.put(f"{B}/settings/decision-weights", json=bad).status_code == 422
    assert client.put(f"{B}/settings/decision-weights", json={**current["weights"], "customer_impact": 1.5}).status_code == 422
    cost_only = {"cost_efficiency": 1, "delivery_feasibility": 0, "supplier_reliability": 0, "customer_impact": 0, "operational_risk": 0}
    assert client.put(f"{B}/settings/decision-weights", json=cost_only).status_code == 200
    run = trigger_and_run(client, "SCENARIO_1", "INC-1001")
    assert run["decision"]["recommended_option"] == "WAIT_PRIMARY"


def test_anomaly_insights_and_data_endpoints(client):
    anomalies = {a["supplier_id"]: a for a in client.get(f"{B}/suppliers/anomalies").json()}
    assert anomalies["SUP-001"]["severity"] == "CRITICAL" and anomalies["SUP-004"]["method"] == "insufficient_data"
    insights = client.get(f"{B}/knowledge/insights").json()
    assert insights["rules_modified_automatically"] is False
    assert next(p for p in insights["supplier_patterns"] if p["supplier_id"] == "SUP-001")["incident_count"] == 5
    assert client.get(f"{B}/data/validate").json()["valid"] is True
    inventory = client.get(f"{B}/data/inventory?limit=5")
    assert len(inventory.json()["rows"]) == 5 and inventory.headers["X-Total-Count"] == "15"
    assert client.get(f"{B}/dashboard/summary").json()["supplier_reliability"][0]["supplier_id"] == "SUP-001"

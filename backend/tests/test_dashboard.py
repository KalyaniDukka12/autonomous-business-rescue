from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def import_api_client():
    import sys
    sys.path.insert(0, str(FRONTEND))
    from api_client import ApiClient
    return ApiClient


@pytest.fixture
def dashboard(client):
    ApiClient = import_api_client()
    at = AppTest.from_file(str(FRONTEND / "streamlit_app.py"), default_timeout=90)
    at.session_state["api"] = ApiClient(http=client)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def go(at, page):
    at.sidebar.radio(key="page").set_value(page).run()
    assert not at.exception, [e.value for e in at.exception]


def texts(at):
    return " ".join(str(e.value) for e in list(at.markdown) + list(at.success) + list(at.info) + list(at.warning)
                    + list(at.error) + list(at.caption) + list(at.subheader))


def cells(element) -> str:
    return " ".join(str(cell) for cell in element.value.values.ravel())


def test_overview_shows_the_headline_metrics(dashboard):
    labels = {m.label for m in dashboard.metric}
    assert {"Total incidents", "Open incidents", "Pending approvals", "Resolved", "Escalated",
            "Financial exposure / day", "High-priority disruptions"} <= labels
    assert "LLM:" in texts(dashboard)


def test_client_demo_flow_from_trigger_to_learning(dashboard, client):
    dashboard.sidebar.button(key="trigger_SCENARIO_1").click().run()
    go(dashboard, "Incidents")
    assert "INC-1001" in cells(dashboard.dataframe[0])
    dashboard.button(key="run").click().run()
    assert client.get("/api/v1/incidents/INC-1001/workflow").json()["paused_for_approval"]

    go(dashboard, "Investigation")
    page = texts(dashboard)
    assert "Confirmed facts" in page and "Inferences" in page and "Unknown / unverified" in page
    assert "Root cause" in " ".join(str(h.value) for h in dashboard.subheader)

    go(dashboard, "Decision comparison")
    assert "HYBRID_TRANSFER_SUPPLIER_SUP-003" in texts(dashboard)
    assert {"final score", "total cost", "supplier reliability", "risk points"} <= set(dashboard.dataframe[0].value.columns)

    go(dashboard, "Human approval")
    dashboard.button(key="reject").click().run()           # a reason is mandatory
    assert any("rejection reason" in e.value for e in dashboard.error)
    assert client.get("/api/v1/approvals?status=PENDING").json()
    dashboard.button(key="approve").click().run()
    assert client.get("/api/v1/incidents/INC-1001").json()["status"] == "EXECUTED"

    go(dashboard, "Execution")
    assert "PO-RESCUE-INC-1001" in cells(dashboard.dataframe[0])

    go(dashboard, "Communication")
    assert len(dashboard.expander) == 4 and "Nothing is ever sent" in texts(dashboard)
    dashboard.text_area(key="body_customer").set_value("Edited by the account manager.")
    dashboard.button(key="save_customer").click().run()
    saved = {d["audience"]: d for d in client.get("/api/v1/incidents/INC-1001").json()["communications"]}
    assert saved["customer"]["body"] == "Edited by the account manager." and saved["customer"]["status"] == "EDITED"

    go(dashboard, "Audit & learning")
    page = texts(dashboard)
    assert "Prevention recommendations" in page and "Similar historical incidents" in page


def test_rejection_with_reason_is_sent_to_the_backend(dashboard, client):
    dashboard.sidebar.button(key="trigger_SCENARIO_1").click().run()
    go(dashboard, "Incidents")
    dashboard.button(key="run").click().run()
    go(dashboard, "Human approval")
    dashboard.text_input(key="reviewer_notes").set_value("budget is frozen")
    dashboard.button(key="reject").click().run()
    history = client.get("/api/v1/incidents/INC-1001/workflow").json()["approval_history"]
    assert history[0]["status"] == "REJECTED" and history[0]["reviewer_notes"] == "budget is frozen"
    assert history[-1]["status"] == "PENDING"


def test_unreachable_backend_is_reported_not_crashed():
    ApiClient = import_api_client()
    at = AppTest.from_file(str(FRONTEND / "streamlit_app.py"), default_timeout=30)
    at.session_state["api"] = ApiClient("http://127.0.0.1:9", timeout=0.5)
    at.run()
    assert not at.exception
    assert any("Cannot reach the API" in e.value for e in at.error)

import os

os.environ["EXPORT_MIRRORS"] = "false"
os.environ["LLM_PROVIDER"] = "deterministic"
os.environ["LOG_LEVEL"] = "ERROR"

import pytest
from fastapi.testclient import TestClient

from app.data.seed_data import reset_and_seed, trigger_scenario
from app.database import build_engine, create_tables, make_session_factory
from app.main import create_app
from app.models.domain_models import ApprovalRequest
from app.orchestration.service import WorkflowService, open_checkpointer
from app.services.llm_service import LLMService
from app.services.narrative_service import NarrativeService


@pytest.fixture
def engine(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path / 'test.db'}")
    create_tables(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture
def db(session_factory):
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def seeded(db):
    reset_and_seed(db)
    return db


@pytest.fixture
def checkpoint_path(tmp_path):
    return str(tmp_path / "checkpoints.db")


@pytest.fixture
def make_workflow(session_factory, checkpoint_path):
    """Factory so a test can build a second service on the same files to simulate a restart."""
    created = []

    def _make(llm: LLMService | None = None) -> WorkflowService:
        service = WorkflowService(session_factory, open_checkpointer(checkpoint_path), NarrativeService(llm or LLMService()))
        created.append(service)
        return service

    yield _make
    for service in created:
        try:
            service.close()
        except Exception:
            pass


@pytest.fixture
def workflow(make_workflow):
    return make_workflow()


@pytest.fixture
def app_paths(tmp_path):
    return f"sqlite:///{tmp_path / 'api.db'}", str(tmp_path / 'api_cp.db')


@pytest.fixture
def make_client(app_paths):
    clients = []

    def _make(llm: LLMService | None = None) -> TestClient:
        client = TestClient(create_app(app_paths[0], app_paths[1], llm), raise_server_exceptions=False)
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()


def trigger(db, scenario_id):
    return trigger_scenario(db, scenario_id)


def approve_pending(db, approval_id, status="APPROVED", notes=""):
    approval = db.get(ApprovalRequest, approval_id)
    approval.status, approval.reviewer_notes = status, notes
    db.commit()
    return approval

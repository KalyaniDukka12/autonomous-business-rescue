import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import get_settings
from app.data.seed_data import reset_and_seed
from app.database import build_engine, create_tables, make_session_factory
from app.logging_config import configure_logging, install_middleware_and_handlers
from app.models.domain_models import Product
from app.orchestration.service import WorkflowService, open_checkpointer
from app.services.llm_service import LLMService
from app.services.narrative_service import NarrativeService

logger = logging.getLogger(__name__)

DESCRIPTION = """Local-first multi-agent runtime that detects supply disruptions, investigates them with cited
evidence, scores recovery options deterministically, pauses for human approval, then simulates execution.
Python performs all math and database changes; the optional local LLM only writes explanations."""


def create_app(database_url: str | None = None, checkpoint_path: str | None = None,
               llm: LLMService | None = None) -> FastAPI:
    settings = get_settings()
    database_url = database_url or settings.database_url
    checkpoint_path = checkpoint_path or settings.checkpoint_db_path
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = build_engine(database_url)
        create_tables(engine)
        session_factory = make_session_factory(engine)
        with session_factory() as db:
            if db.query(Product).count() == 0:
                reset_and_seed(db)
        llm_service = llm or LLMService(settings)
        workflow = WorkflowService(session_factory, open_checkpointer(checkpoint_path), NarrativeService(llm_service))
        app.state.session_factory, app.state.workflow, app.state.llm = session_factory, workflow, llm_service
        logger.info("Business Rescue backend ready (database=%s, checkpoints=%s)", database_url, checkpoint_path)
        yield
        workflow.close()
        engine.dispose()

    app = FastAPI(title="Autonomous Business Rescue Agent", version="2.0.0", description=DESCRIPTION, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Total-Count", "X-Request-ID"])
    install_middleware_and_handlers(app)
    app.include_router(router)
    return app


app = create_app()

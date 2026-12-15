import logging

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


def build_engine(url: str) -> Engine:
    is_sqlite = url.startswith("sqlite")
    options: dict = {"connect_args": {"check_same_thread": False}} if is_sqlite else {}
    if url in ("sqlite://", "sqlite:///:memory:"):
        options["poolclass"] = StaticPool
    engine = create_engine(url, future=True, **options)
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def create_tables(engine: Engine) -> None:
    """Create tables; rebuild the demo database when an older schema is detected."""
    from app.models import domain_models  # noqa: F401  (registers the models)

    existing = inspect(engine)
    outdated = False
    for table in Base.metadata.sorted_tables:
        if existing.has_table(table.name):
            have = {column["name"] for column in existing.get_columns(table.name)}
            if {column.name for column in table.columns} - have:
                outdated = True
    if outdated:
        logger.warning("Database schema is outdated; rebuilding the demo database")
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.runtime.migration import MigrationContext as RuntimeMigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.database import Base
from app.models import *  # noqa: F401, F403


def compare_models_to_database(engine: Engine) -> list:
    """Return Alembic autogenerate diffs (empty list means models match DB schema)."""
    with engine.connect() as connection:
        context = MigrationContext.configure(connection=connection)
        return compare_metadata(context, Base.metadata)


def current_alembic_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        context = RuntimeMigrationContext.configure(connection=connection)
        return context.get_current_revision()


def drop_all_application_objects(engine: Engine) -> None:
    """Drop public schema objects (not the database itself). For migration tests only."""
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        conn.execute(text("GRANT ALL ON SCHEMA public TO public"))

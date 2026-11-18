"""Shared fixtures for PostgreSQL migration integration tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app.config import get_settings

get_settings.cache_clear()

MIGRATION_TEST_DB = os.getenv("POMLEAD_MIGRATION_TEST_DATABASE", "pomlead_migration_test")


def _normalize_host_for_local(url: str) -> str:
    """Docker Compose service hostnames are not reachable from the host running pytest."""
    return (
        url.replace("@pomlead-postgres:5432", "@localhost:5437")
        .replace("@pomlead-postgres/", "@localhost:5437/")
    )


def _admin_url() -> str:
    from app.config import get_settings

    base = _normalize_host_for_local(get_settings().database_url_sync)
    # postgresql+psycopg://user:pass@host:port/dbname
    prefix, _, rest = base.partition("://")
    creds, _, hostpart = rest.rpartition("@")
    host, _, _dbname = hostpart.partition("/")
    return f"{prefix}://{creds}@{host}/postgres"


def _test_db_url() -> str:
    from app.config import get_settings

    base = _normalize_host_for_local(get_settings().database_url_sync)
    return base.rsplit("/", 1)[0] + f"/{MIGRATION_TEST_DB}"


def postgres_migration_test_available() -> bool:
    try:
        engine = create_engine(_admin_url(), pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def migration_test_db_url():
    if not postgres_migration_test_available():
        pytest.skip("PostgreSQL not reachable for migration tests (start Docker stack on port 5437)")
    admin = create_engine(_admin_url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": MIGRATION_TEST_DB},
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{MIGRATION_TEST_DB}"'))
    admin.dispose()
    url = _test_db_url()
    yield url
    # Leave DB in place for inspection; tests reset schema internally


@pytest.fixture
def clean_migration_db(migration_test_db_url):
    from app.db_migrations.drift import drop_all_application_objects

    engine = create_engine(migration_test_db_url)
    drop_all_application_objects(engine)
    engine.dispose()
    yield migration_test_db_url
    engine = create_engine(migration_test_db_url)
    drop_all_application_objects(engine)
    engine.dispose()

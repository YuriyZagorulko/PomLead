"""Alembic migration policy tests (graph + PostgreSQL integration)."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from app.db_migrations.drift import compare_models_to_database, current_alembic_revision
from app.db_migrations.graph import analyze_migration_graph

pytest_plugins = ["tests.migration_conftest"]

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _cfg(db_url: str | None = None) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    if db_url:
        cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_migration_graph_single_head_and_linear_chain():
    report = analyze_migration_graph(_cfg())
    assert report.ok, report.errors
    assert len(report.roots) == 1
    assert len(report.heads) == 1
    assert report.roots[0] == "001_initial"
    assert report.heads[0] == "013_unified_people_search"
    assert report.linear_chain[-1] == "013_unified_people_search"


def test_check_migrations_script_exits_zero():
    import subprocess

    proc = subprocess.run(
        ["python", "scripts/check_migrations.py"],
        cwd=BACKEND_ROOT,
        env={**__import__("os").environ, "PYTHONPATH": str(BACKEND_ROOT)},
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_fresh_database_upgrades_to_head(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == "013_unified_people_search"
    diffs = compare_models_to_database(engine)
    assert diffs == [], f"Schema drift after upgrade: {diffs}"
    engine.dispose()


def test_upgrade_from_previous_revision(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    script = ScriptDirectory.from_config(cfg)
    head = script.get_heads()[0]
    head_rev = script.get_revision(head)
    assert head_rev.down_revision is not None
    prev = head_rev.down_revision
    if isinstance(prev, tuple):
        pytest.skip("Head has branched down_revision")
    command.upgrade(cfg, prev)
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == prev
    engine.dispose()
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == head
    diffs = compare_models_to_database(engine)
    assert diffs == []
    engine.dispose()


def test_downgrade_one_step_then_upgrade(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "head")
    script = ScriptDirectory.from_config(cfg)
    head = script.get_heads()[0]
    head_rev = script.get_revision(head)
    prev = head_rev.down_revision
    assert prev and not isinstance(prev, tuple)
    command.downgrade(cfg, prev)
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == prev
    engine.dispose()
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == head
    diffs = compare_models_to_database(engine)
    assert diffs == []
    engine.dispose()


def test_full_downgrade_to_base_and_upgrade(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) is None
    engine.dispose()
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == "013_unified_people_search"
    diffs = compare_models_to_database(engine)
    assert diffs == []
    engine.dispose()

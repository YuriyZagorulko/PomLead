#!/usr/bin/env python3
"""PomLead Alembic migration policy enforcement.

Exit 0 when the migration graph is valid (single root, single head, linear chain).
Optionally compare SQLAlchemy models to a database after upgrade (--check-models).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from alembic import command
from alembic.config import Config

from app.db_migrations.drift import compare_models_to_database, current_alembic_revision
from app.db_migrations.graph import analyze_migration_graph


def _alembic_config(database_url: str | None = None) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    if database_url:
        cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate PomLead Alembic migration policy")
    parser.add_argument(
        "--check-models",
        action="store_true",
        help="Upgrade DATABASE_URL_SYNC (or --database-url) to head and compare SQLAlchemy metadata",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Sync SQLAlchemy URL for model drift check (default: DATABASE_URL_SYNC from settings)",
    )
    args = parser.parse_args(argv)

    cfg = _alembic_config()
    report = analyze_migration_graph(cfg)

    print("Alembic roots:", report.roots)
    print("Alembic heads:", report.heads)
    print("Linear chain:", " -> ".join(report.linear_chain))

    if report.errors:
        print("\nMigration graph violations:", file=sys.stderr)
        for err in report.errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if args.check_models:
        from sqlalchemy import create_engine

        from app.config import get_settings

        url = args.database_url or get_settings().database_url_sync
        engine = create_engine(url)
        command.upgrade(_alembic_config(url), "head")
        rev = current_alembic_revision(engine)
        diffs = compare_models_to_database(engine)
        if rev != report.heads[0]:
            print(
                f"Database revision {rev!r} does not match head {report.heads[0]!r}",
                file=sys.stderr,
            )
            return 1
        if diffs:
            print("Model/schema drift detected (autogenerate would emit changes):", file=sys.stderr)
            for item in diffs:
                print(f"  - {item}", file=sys.stderr)
            return 1
        print("Model/schema drift check: OK")

    print("Migration policy check: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

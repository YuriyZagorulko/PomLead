# Database migrations (Alembic)

PomLead uses **Alembic** with a **strict single-head, linear** migration history. All schema changes must go through version-controlled migrations.

Agent policy: read **`AGENTS.md`** and **`.agents/skills/alembic-migrations/SKILL.md`** before changing models or schema.

## Current chain (audit)

```
001_initial → 002_discovery → 003_enrichment → 004_enrichment_v31 → 005_ai_provider_settings → 006_ai_provider_configurations → 011_client_qualification (head)
```

One root (`001_initial`), one head (`011_client_qualification`), no branches.

## Prerequisites

- PostgreSQL running (Docker Compose: host port **5437**)
- Python venv with `backend/requirements.txt` installed

From the repository root, copy `.env` so `DATABASE_URL_SYNC` matches your Postgres credentials.

## Commands (from `backend/`)

Set `PYTHONPATH=.` for all commands below.

### Check policy (required before finishing DB work)

```bash
python scripts/check_migrations.py
```

Optional model drift check (upgrades DB to head, compares SQLAlchemy metadata):

```bash
# Use a disposable DB URL — not production pomlead
export DATABASE_URL_SYNC=postgresql+psycopg://pomlead:PASSWORD@localhost:5437/pomlead_migration_test
python scripts/check_migrations.py --check-models
```

### Current revision

```bash
export DATABASE_URL_SYNC=postgresql+psycopg://pomlead:PASSWORD@localhost:5437/pomlead
alembic current
```

### Heads (must be exactly one)

```bash
alembic heads
```

### History

```bash
alembic history --verbose
```

### Apply migrations

**Docker (recommended):** the `pomlead-backend` service runs `alembic upgrade head` on startup.

**Manual from host:**

```bash
export DATABASE_URL_SYNC=postgresql+psycopg://pomlead:PASSWORD@localhost:5437/pomlead
alembic upgrade head
```

Inside Compose containers, use hostname `pomlead-postgres:5432` in `DATABASE_URL_SYNC`.

### Create a migration

```bash
alembic heads   # note the single head revision id
alembic revision --autogenerate -m "005_short_description"
# Manually review backend/alembic/versions/005_*.py (upgrade + downgrade)
python scripts/check_migrations.py
```

New files must set `down_revision` to the previous head. Never add a second root or a merge revision.

## Automated tests

Graph validation (no Postgres):

```bash
PYTHONPATH=. pytest tests/test_migrations.py::test_migration_graph_single_head_and_linear_chain -q
PYTHONPATH=. pytest tests/test_migrations.py::test_check_migrations_script_exits_zero -q
```

Full migration integration (dedicated DB `pomlead_migration_test`, created automatically):

```bash
# Docker Postgres on 5437 must be running; root .env loaded for credentials
PYTHONPATH=. pytest tests/test_migrations.py -q
```

Tests **never** target the main `pomlead` database for destructive downgrade/upgrade cycles; they reset schema inside `pomlead_migration_test` only.

## Rules (short)

| Allowed | Prohibited |
|---------|------------|
| Linear Alembic revisions | Multiple heads or branches |
| Reviewed autogenerate | Blind autogenerate |
| Raw SQL inside migrations | Manual DDL on app DBs |
| `upgrade()` + `downgrade()` | Models without migrations |
| `python scripts/check_migrations.py` | Merge revisions as routine fix |

## Troubleshooting

**Multiple heads:** stop and report `alembic heads` / `alembic history`. Do not add migrations until a consolidation plan is approved.

**Drift:** DB schema differs from models — add a forward migration; do not patch prod manually.

**Host vs Docker URL:** pytest and local Alembic use `localhost:5437`; Compose services use `pomlead-postgres:5432`.

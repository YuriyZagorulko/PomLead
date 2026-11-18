---
name: alembic-migrations
description: >-
  PomLead Alembic migration policy — single head, linear history, no manual schema
  changes. Use before any SQLAlchemy model, table, column, index, constraint, FK,
  relationship, or persistent data migration work.
---

# PomLead — Alembic migrations (strict)

## Policy summary

PomLead must always have:

- Exactly **one** Alembic head
- Exactly **one** migration root
- Exactly **one** linear revision chain (no branches)

All persistent schema and data shape changes **must** be version-controlled Alembic migrations. Manual production SQL, untracked DDL, and models without migrations are **prohibited**. Merge revisions are **not** a normal development workflow.

## Before every schema-related change

1. Read this skill (you are here).
2. Inspect SQLAlchemy models under `backend/app/models/`.
3. Inspect `backend/alembic/env.py` and `backend/alembic/versions/`.
4. From `backend/` with `PYTHONPATH=.`:

   ```bash
   alembic heads
   alembic history
   python scripts/check_migrations.py
   ```

5. Identify the **single** current head; new migrations must set `down_revision` to that revision id.
6. Implement model changes.
7. Create migration (`alembic revision --autogenerate -m "..."` or hand-written); **review every line** — autogenerate is never trusted blindly.
8. Implement **`upgrade()` and `downgrade()`** (document irreversible data steps).
9. Run:

   ```bash
   python scripts/check_migrations.py
   PYTHONPATH=. pytest tests/test_migrations.py -q
   PYTHONPATH=. pytest -q
   ```

10. Confirm still exactly **one** head and a connected linear chain.

## Creating a migration

```bash
cd backend
export PYTHONPATH=.
alembic heads                    # must show one head
alembic revision --autogenerate -m "005_short_description"
# edit backend/alembic/versions/005_*.py — review upgrade/downgrade
python scripts/check_migrations.py --check-models   # optional drift check on DB
```

Naming: descriptive file and message, e.g. `005_add_campaign_suppression_fields`.

## Applying migrations

**Docker (default):** backend container runs `alembic upgrade head` on start.

**Local / manual:**

```bash
cd backend
export PYTHONPATH=.
export DATABASE_URL_SYNC=postgresql+psycopg://pomlead:PASSWORD@localhost:5437/pomlead
alembic upgrade head
alembic current
```

Use **`localhost:5437`** from the host; use **`pomlead-postgres:5432`** inside Compose.

## Prohibited

- Manual `ALTER TABLE` / `CREATE TABLE` on app DBs outside Alembic
- Schema changes only in Python models without a migration
- Multiple heads or parallel `down_revision` branches
- New root migrations (`down_revision = None`) after `001_initial`
- Alembic merge revisions to “paper over” branches
- Fixing prod drift with one-off SQL instead of a migration
- Dropping columns/tables without explicit justification and safe downgrade notes

## Safety

- Prefer nullable new columns; backfill in migration when needed.
- Avoid accidental data loss; use transactions where appropriate.
- Keep indexes/constraints consistent with SQLAlchemy models.
- Raw SQL inside migrations is allowed if version-controlled and documented.

## Enforcement

Run before completing any DB-related task:

```bash
cd backend && PYTHONPATH=. python scripts/check_migrations.py
```

See **`docs/database-migrations.md`** for full developer workflow and test database setup.

## Multiple heads already present?

Do **not** add random migrations. Report `alembic history` and `alembic heads`, whether revisions are applied in prod, and propose **safe linear consolidation** without rewriting applied history unless the user explicitly approves.

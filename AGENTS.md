# PomLead — agent instructions

PomLead is a self-hosted B2B lead-gen CRM. Keep it isolated from **Gadgeto** and **Pomvix**.

## Fixed ports (do not change without explicit approval)

| Service   | Host port |
|-----------|-----------|
| Frontend  | 4317      |
| Backend   | 4318      |
| PostgreSQL| 5437      |
| Redis     | 6387      |

Docker project: `pomlead`. Do not commit or push unless the user asks.

## Database and schema (mandatory)

**Before any work on SQLAlchemy models, tables, columns, indexes, constraints, foreign keys, relationships, or persistent data migrations:**

1. Read and follow **`.agents/skills/alembic-migrations/SKILL.md`** (also mirrored at `.cursor/skills/alembic-migrations/SKILL.md`).
2. Run `python scripts/check_migrations.py` from `backend/` (with `PYTHONPATH=.`).
3. Confirm exactly **one** Alembic head and **one** linear migration chain.

### Non‑negotiable rules

- Exactly **one** Alembic head and **one** continuous, linear revision history.
- Every schema change goes through a **new** Alembic revision whose `down_revision` is the current single head.
- **No** parallel branches, **no** second root, **no** merge revisions as normal workflow.
- **No** manual `ALTER TABLE` / ad-hoc SQL against app databases for schema changes.
- Models and migrations must stay in sync; review autogenerate output manually.
- Do not create migrations when a task has no schema change.

Full workflow and commands: **`docs/database-migrations.md`**.

## Backend tests

```bash
cd backend && PYTHONPATH=. pytest -q
```

Migration integration tests use PostgreSQL (`pomlead_migration_test` on port **5437** when Docker is running).

## Frontend

Client API: `NEXT_PUBLIC_API_URL`. Server Components in Docker: `API_INTERNAL_URL` → `http://pomlead-backend:8000`.

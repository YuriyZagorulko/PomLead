# PomLead — agent instructions

PomLead is a self-hosted B2B lead-gen CRM. Keep it isolated from **Gadgeto** and **Pomvix**.

## Fixed ports (do not change without explicit approval)

| Service   | Host port |
|-----------|-----------|
| Frontend  | 4317      |
| Backend   | 4318      |
| PostgreSQL| 5437      |
| Redis     | 6387      |

Docker project: `pomlead`. Git rules: see the section below.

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

## Git — обязательные правила

- Работаем только в ветке `main`.
- Новые ветки не создавать без явного разрешения пользователя. Если считаешь, что ветка нужна, — спроси и объясни зачем.
- `git commit` — только с явного разрешения пользователя. В конце задачи оставляй изменения незакоммиченными: покажи `git status` и `git diff --stat` и предложи текст коммита.
- `git push` — только с явного разрешения пользователя.
- Без разрешения не выполнять операции, которые меняют историю или могут потерять изменения: merge, rebase, `reset --hard`, cherry-pick, `stash drop`, удаление веток, force push.
- Разрешение действует только на то конкретное действие, о котором сказал пользователь, а не на будущее.

## Partner Agencies

При работе над Partner Agencies сначала прочитай скилл partner-agencies (`.claude/skills/partner-agencies/SKILL.md`).

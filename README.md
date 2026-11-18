# PomLead

Self-hosted AI-powered B2B lead generation and email outreach CRM.

## Prerequisites

- Docker and Docker Compose
- Ports available on the host (defaults below)

## Quick start (production-style images)

```bash
cd /home/yuri/Desktop/my/projects/PomLead
cp .env.example .env
# Edit .env if needed (ports, SECRET_KEY, passwords)

docker compose up --build -d
```

The default frontend image runs **`next build` + `node server.js`**. UI changes require **`docker compose up --build pomlead-frontend`**. For day-to-day coding, use the development override below.

## Development (automatic reload)

Bind-mounts source code and runs **Next.js dev** + **Uvicorn `--reload`**. Postgres and Redis use the same persistent volumes as production compose.

```bash
# Start (first time or after dependency/Dockerfile changes)
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d

# Stop (keeps DB/Redis volumes)
docker compose -f docker-compose.yml -f docker-compose.dev.yml down

# Logs
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs -f pomlead-frontend pomlead-backend

# Rebuild when package.json, requirements.txt, or Dockerfiles change
docker compose -f docker-compose.yml -f docker-compose.dev.yml build pomlead-frontend pomlead-backend
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

Ordinary edits to `.tsx`, `.ts`, `.py`, and CSS reload automatically. **Rebuild** when you change `package.json`, `requirements.txt`, or Dockerfiles. **Restart** `pomlead-celery-worker` after Celery task code changes (workers do not auto-reload).

Optional in `.env` if file watching fails inside Docker: `WATCHPACK_POLLING=true` and/or `WATCHFILES_FORCE_POLLING=true`.

Open:

- **Frontend:** http://localhost:4317
- **Backend API:** http://localhost:4318
- **API docs:** http://localhost:4318/docs

## Default ports

| Service    | Host port | Container |
|-----------|-----------|-----------|
| Frontend  | 4317      | 3000      |
| Backend   | 4318      | 8000      |
| PostgreSQL| 5437      | 5432      |
| Redis     | 6387      | 6379      |

All ports are overridden via `.env` (`POMLEAD_*_PORT` variables).

## Isolation

- Compose project name: `pomlead`
- Network: `pomlead_network`
- Volumes: `pomlead_postgres_data`, `pomlead_redis_data`
- Container names prefixed with `pomlead-`

This stack does not reuse Gadgeto or Pomvix databases or Redis instances.

## Development

### Backend tests (local)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. pytest -q
```

### Database migrations

See **[docs/database-migrations.md](docs/database-migrations.md)**. Before schema changes, read **`AGENTS.md`** and run:

```bash
cd backend && PYTHONPATH=. python scripts/check_migrations.py
```

### Frontend typecheck (local)

```bash
cd frontend
npm install
npm run typecheck
npm run build
```

## Backup

PostgreSQL data lives in the Docker volume `pomlead_postgres_data`:

```bash
docker exec pomlead-postgres pg_dump -U pomlead pomlead > pomlead_backup.sql
```

## Stage 2 — Lead discovery

- Modular discovery sources (case studies, portfolios, customer stories, directories, search-assisted crawl, manual URLs)
- Agency case study crawler (HTTPX + BeautifulSoup, robots.txt, rate limits)
- Brave Search API provider (optional; manual seed URLs fallback)
- Celery-backed discovery jobs with progress in PostgreSQL
- Lead Finder UI and Discovery Jobs management
- Selective CRM import with duplicate detection and evidence preservation

### Search provider setup

1. Create a Brave Search API key at https://brave.com/search/api/
2. Open **Settings → Search API**, enable the integration, paste the API key
3. Optionally set config `{"provider": "brave"}` (default)
4. Use **Test connection** to verify

If no search key is configured, add agency homepage URLs under **Manual seed URLs** in Lead Finder.

Open a past run from **Discovery Jobs** via **Results** (`/lead-finder?job=<id>`) — job stats and saved results load from the API (survives reload).

## Stage 3 — Contact & email discovery

- **Email Discovery** UI: multi-company selection, role filters, Hunter + public website crawl, verification, CRM import, CSV export
- **Hunter.io** (live): Domain Search, Email Finder, Email Verifier ([API docs](https://hunter.io/api-documentation/v2))
- **Public website** crawl: `/about`, `/team`, `/leadership`, etc.
- **Mock mode**: `POMLEAD_MOCK_PROVIDERS=1` or Hunter Settings config `{"use_mock": true}` — results include `"is_mock": true` in audit JSON (never presented as live data without the mock banner)
- Apollo, Snov.io, Prospeo: adapter stubs only (test connection reports not implemented)
- Alembic migration `003_contact_enrichment`: `contact_emails`, verification history, contact discovery jobs/results/logs; extended `contacts` (roles, priority, manual_lock, do_not_contact)
- Alembic migration `004_enrichment_v31`: result provenance (`person_key`, `is_preferred_email`, `email_finder_called`, `discovery_outcome`, `methods_used`, `alternate_emails_json`), `provider_api_calls` audit table

### Enrichment pipeline (Stage 3.1)

Default batch order:

1. Public website crawl → names and titles (no invented names)
2. Role normalization and target-role filter
3. **Hunter Email Finder** when first name, last name, and company domain are known (skipped when identifiers are missing)
4. Optional **Hunter domain search** (off by default — extra credits)
5. Optional verification (reuses results ≤30 days unless **Force refresh** on the job)
6. All emails kept; one row per address with a **preferred** flag (heuristic, overridable in UI)

Credit / dedup:

- Email Finder reuse window: 14 days (logged as `reused` on `provider_api_calls`)
- Domain search reuse: 7 days per domain
- Verification reuse: 30 days
- Job config `force_refresh: true` or per-contact **Re-enrich** bypasses reuse

Hunter credit rules (from Hunter help — not uniform across operations):

- Domain search: ~1 credit per 1–10 emails returned
- Email Finder: 1 credit when an email is found
- Email Verifier: 0.5 credits per call

Live Hunter responses are handled for auth (401), insufficient credits (402), rate limits (429), timeouts, and invalid parameters. Without a configured API key, use mock mode; live integration is only verified when a real key is present.

### Hunter setup

1. Sign up at [hunter.io](https://hunter.io) and create an API key ([API pricing/credits](https://hunter.io/api)).
2. **Settings → Hunter** → Enable → paste `api_key` → **Test connection** (calls `/v2/account`).
3. Implemented operations:
   - `GET /v2/domain-search` — emails + positions for a domain
   - `GET /v2/email-finder` — available in provider (used when extending finder flow)
   - `GET /v2/email-verifier` — verification during enrichment jobs
4. Credit usage (per Hunter help docs): domain search ~1 credit per 1–10 emails returned; finder 1 credit when an email is found; verifier 0.5 credits per call.

### Run contact discovery

1. Add companies in **Companies** (with domains).
2. Open **Email Discovery**, select companies and roles, enable Hunter and/or public website.
3. **Start enrichment** — Celery job runs; refresh shows contacts with verification and priority score explanations.
4. Select rows → **Import to CRM** (respects `manual_lock` on existing contacts).

### Tests

```bash
cd backend && PYTHONPATH=. pytest -q
```

## Stage 1 scope

- Dashboard with live backend metrics
- Companies & contacts CRUD, search, pagination
- CSV import/export
- Integration settings (encrypted secrets, mock test)
- Celery worker wired (health task only)
- Placeholder pages for discovery, email, campaigns (Stages 2–5)

## Environment variables

See `.env.example` for the full list.

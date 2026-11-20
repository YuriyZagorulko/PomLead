# Stage 3 enrichment operations

Stage 3 stores proposals in the tables added by `018_crm_enrichment`. Accepting a fact is the only path that writes a CRM field. `data_status` stays unchanged.

## What was adapted from the architecture

- CRM contacts are `crm_people`. Fact entity kind is `person`.
- Review statuses are `proposed`, `needs_review`, `accepted`, and `rejected`. There is no `superseded` status.
- The legacy AI provider interface can test a connection and complete chat for OpenAI, OpenRouter, and Anthropic. It has no tool registry. Enrichment tools live in the enrichment service and call that same chat helper. Cursor is not used for extraction.
- Provider result `risky` is stored as check result `unknown`, with the provider payload in `raw_json`. The check constraint has no `risky` value.
- SMTP verification is not executed.
- Domain Search and Apollo, Snov, and Prospeo run only when a request sets `allow_paid`, `confirm_paid`, and the matching provider list. The default run leaves them off.
- A bulk run is one Celery task. Pause and cancel are checked between entities. The worker does not fan out parallel database sessions.
- MX checks use a DNS MX query. Syntax and MX results are never stored as valid. A DNS failure is stored as unknown.
- A repeated Hunter finder for the same domain and name within 30 days reuses the stored result and does not spend another credit.
- CRM routes still have no login. Enrichment uses the same local API.

## Local run

The backend container applies migrations on startup. The Celery worker must be restarted after this code is added so it imports `pomlead.run_crm_enrichment_run`.

```bash
docker restart pomlead-celery-worker
```

Open `http://localhost:4317/enrichment`.

A public run queues website, syntax, MX, and the AI planner. Paid Hunter lookup is included only when the confirmation box is checked. The credit cap defaults to 34. The run refuses to be created when paid calls are requested without confirmation.

## First Cleveroad campaign

Do not start it until you want public fetches and, only if you confirm, Hunter lookups.

1. Leave the paid box unchecked for a public-only pass.
2. Enter one company id and queue it. Read the estimate before queuing a larger set.
3. Accept or reject facts from the record page or the review queue.
4. Turn on paid Hunter only for the 29 known people, with the cap at 34 credits. Leave Domain Search and the other people providers off.

Imported Cleveroad values with provenance confidence `confirmed` return HTTP 409 on accept. The proposal stays for review.

## Tests

Backend enrichment tests use the in-memory SQLite app and fake tools. They do not call Hunter. Migration tests still use `pomlead_migration_test` on port 5437.

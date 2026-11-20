# PomLead — Stage 3: Company & Contact Enrichment

Status: architecture proposal. No schema, API, or data changes are included in this document.
Baseline: local CRM at Alembic `017_crm_identification`, 40 companies, 40 projects, 29 people, 75 links.
The design is for any CRM company or person. Cleveroad is only the first dataset.

## 1. Current architecture

PomLead has two stores.

The CRM is the product surface. Tables `crm_companies`, `crm_projects`, `crm_people`, and the three link tables are served by `/api/v1/crm`. Companies and projects have `identification_status` (`confirmed`, `probable`, `anonymous`, `not_a_client`) and `data_status` (`confirmed`, `unconfirmed`). People have `data_status` only. Email addresses and verification stay paired: `valid`, `invalid`, `catch_all`, `unknown`, `not_found`. An address is `unknown` until a status is set. An empty address is `not_found`. Field evidence lives in `provenance_json` as one object per field: `source`, `source_url`, `checked_at`, `confidence`. Record sources live in `sources_json`. Company–person links store `job_title`, `relationship_type`, `is_current`, and dates. There is no provenance on a link.

The older lead-generation store is still in the database and still wired to Celery. It uses `companies`, `contacts`, discovery jobs, contact-discovery jobs, people-search jobs, and company-research jobs. Its UI routes were removed in Stage 1. Its API routes remain under `/api/v1`. Those jobs write to the legacy tables, not to `crm_*`.

AI configuration is a singleton active provider among OpenAI, OpenRouter, Anthropic, and Cursor. OpenAI, OpenRouter, and Anthropic are chat-completion providers. Cursor is a separate agent runtime. The shared provider interface can test a connection and list models. It cannot complete a prompt. The only generation path is a private HTTP call inside the legacy query planner, and it only calls OpenAI and OpenRouter.

Integrations store encrypted credentials for Hunter, Apollo, Snov, Prospeo, a generic email verifier, search, and SMTP sending. Celery workers already run discovery, contact discovery, people search, and company research, with retries on some tasks and revoke-on-cancel for discovery jobs.

## 2. What can be reused

Reuse these pieces behind a CRM-facing adapter. Do not point them at `crm_*` by changing their current writers.

| Existing piece | Reuse |
|---|---|
| `parse_http_url`, `parse_email`, `pair_email_status`, `parse_provenance` | Validate anything that is later accepted onto a CRM record |
| CRM create/link services | Create a person or a company–person link only after a human accepts that proposal |
| `HttpFetcher` | Fetch a public company site with delay and retry |
| `normalize_domain` | Turn a website into a lookup key |
| `resolve_company_website`, Wikidata profile, public-page contact extraction | Company and public-email candidates |
| `normalize_role` and `DEFAULT_TARGET_ROLES` | Rank founder, CEO, CTO, VP Engineering, Head of Engineering, Head of Product, and managing director without making that list exclusive |
| Hunter, Apollo, Snov, and Prospeo provider clients | Email and person lookup |
| `ProviderApiCall` pattern and `CREDIT_ESTIMATES` | Cache a paid call and estimate cost before spending |
| `EmailVerificationHistory` shape | Append-only verification results |
| `IntegrationSetting` and `AIProviderSetting` | Credentials and the active model |
| Celery job status, progress, `celery_task_id`, and discovery cancel | Run, pause, and stop a batch |
| Company and person detail pages | Entry points for one-record enrichment and review |

## 3. Limitations

- A CRM field has one current provenance object. A new write replaces it. There is no history and no per-field review state.
- Imported Cleveroad provenance uses `confidence: confirmed` for identified research. That means “the research source identified this value,” not “a person has reviewed the CRM record.” All 40 companies and 40 projects are `data_status = unconfirmed`. An enrichment writer that treated `data_status` alone as the lock would overwrite that research.
- Provenance cannot say which check produced an email. `primary_email_status` is the current status of the one stored address.
- Legacy email vocabulary is different: `public`, `provider_discovered`, `inferred`, `verified`, `risky`, `bounced`, `accept_all`. Writing those values onto a CRM email status would fail the CRM check constraint or, worse, blur discovery and verification.
- `HunterProvider` comments describe an older credit rule. Hunter’s current all-in-one plans charge 1 credit per revealed email and 0.5 credit per verification. The code comment must not be used as the budget.
- Legacy enrichment commits as it goes, including inside job logging. A failed company can leave a partial legacy company. That pattern must not be copied onto CRM records.
- The AI provider interface cannot return structured facts. Cursor is not a chat-completion provider.
- CRM companies have no normalized domain and no technology list. Projects have technologies. Industry is a lookup id, and none of the 40 companies has one.
- Company–person `relationship_type` currently holds source employment text such as `CURRENT` and `NOT RECONFIRMED`. That text is evidence. It is not a role enum.
- CRM routes have no authentication. New enrichment routes inherit that local exposure.
- People-search tests still fail on the host because pytest does not load the repo-root database password. That is pre-existing and outside this stage.

Current gaps in the imported set, measured read-only on 19 Nov 2026:

| Field | Filled |
|---|---:|
| Company website | 21 / 40 |
| Company LinkedIn | 12 / 40 |
| Company city | 14 / 40 |
| Company country | 39 / 40 |
| Company industry | 0 / 40 |
| Company size | 11 / 40 |
| Company general email | 10 / 40 |
| Person title | 29 / 29 |
| Person LinkedIn | 3 / 29 |
| Person email | 0 / 29 |
| Person phone | 10 / 29 |

## 4. Proposed Stage 3 architecture

Enrichment produces proposals. It does not edit the canonical CRM field.

```text
CRM record
    │
    ▼
Enrichment run ── task per company or person
    │
    ├── tool registry (site, DNS, Hunter, people providers, AI planner)
    ▼
Facts and email observations
    │
    ├── review: accept, reject, or leave for a person
    ▼
CRM field, provenance, and link — only on accept
```

A fact has a value, a field name, a source label, a source URL, a retrieval time, a confidence, and a review status: `proposed`, `needs_review`, `accepted`, or `rejected`. Confidence is `low`, `probable`, or `high`. It is not the CRM `identification_status` and it is not `data_status`.

Acceptance is a separate service call. It uses the existing CRM validation and writes the field plus provenance. The record stays `data_status = unconfirmed` until a person reviews the record. Acceptance never sets `identification_status` and never sets an email status to `valid` by itself.

Protected fields stay as they are. A canonical value is protected when it is non-empty and any of these is true: the record is `data_status = confirmed`, the current provenance confidence is `confirmed`, or the field carries an explicit lock. The imported Cleveroad values are protected because their provenance confidence is `confirmed`. A conflicting enrichment result stays a proposal with review status `needs_review`. Empty fields are also proposals. They become canonical only when someone accepts them.

Employment is a fact about the company–person link: title, current or not, and the evidence date. Accepting it updates that link. It does not rewrite `relationship_type` text that came from research. A newly discovered person is created, with `data_status = unconfirmed` and `primary_email_status = not_found`, only when the person proposal is accepted. The company link is created in the same accept action.

The tool registry is fixed. The model may choose among registered tools. It may not invent a tool, a URL, or a fact. A model result without a source URL is discarded and stored as an unsupported attempt, not as a fact.

## 5. Database changes

One new linear revision, `018_crm_enrichment`, with `down_revision = 017_crm_identification`. Revision `017` stays unchanged. No backfill of Cleveroad rows. New columns on CRM companies are nullable and empty.

Add to `crm_companies`:

- `normalized_domain`, `varchar(255)`, nullable, indexed.
- `technologies_json`, text, nullable. Same list shape the projects already use.

Add tables:

`crm_enrichment_runs`

- `id`, `name`, `status` (`pending`, `queued`, `running`, `paused`, `completed`, `failed`, `cancelled`)
- `target_kind` (`company`, `person`, `mixed`)
- `scope_json`, `options_json`
- `celery_task_id`, `progress_percent`, `progress_message`, `error_message`
- counters: `entities_total`, `entities_done`, `entities_failed`, `entities_skipped`
- budget: `credit_budget`, `credits_used`, `cost_cap_usd`, `cost_used_usd`
- `started_at`, `finished_at`, timestamps

`crm_enrichment_tasks`

- `run_id`, `entity_kind`, `entity_id`, `status`, `attempt_count`, `skip_reason`, `error_message`
- unique `(run_id, entity_kind, entity_id)`

`crm_enrichment_facts`

- `entity_kind`, `entity_id`, optional `link_kind` and `link_id` for a company–person fact
- `field_name`, `value_text`
- `source`, `source_url`, `retrieved_at`, `confidence`, `review_status`
- `run_id`, `task_id`, `tool_name`
- `evidence_json` for the short excerpt that supports the value
- `reviewed_at`, `review_note`
- index `(entity_kind, entity_id, field_name, review_status)`

`crm_email_observations`

- `owner_kind` (`company` or `person`), `owner_id`
- `email`, `discovery_source`, `source_url`, `retrieved_at`
- `observation_status` (`found` or `not_found`)
- unique `(owner_kind, owner_id, email, discovery_source)` so the same provider does not insert the same address twice
- this table does not use `valid` or `catch_all`

`crm_email_checks`

- `observation_id`, `method` (`syntax`, `mx`, `provider`, `smtp`)
- `provider`, `result` (`valid`, `invalid`, `catch_all`, `unknown`, `error`)
- `score`, `raw_json`, `checked_at`, `credit_cost`
- append-only

`crm_provider_usage`

- `provider`, `operation`, `cache_key`, `entity_kind`, `entity_id`
- `success`, `error_type`, `credits`, `reused`, `created_at`
- lookup index `(provider, operation, cache_key)`

No foreign keys from these tables to legacy `companies` or `contacts`.

## 6. Alembic plan

- Confirm one head, `017_crm_identification`, immediately before writing the revision.
- Generate `018_crm_enrichment` with that down revision. Review the autogenerate diff by hand.
- Upgrade adds the two nullable company columns, six tables, checks, and indexes. It updates no existing row.
- Downgrade drops the new tables and the two columns. It does not touch provenance, emails, or links.
- Run `python scripts/check_migrations.py` from `backend/` and the migration tests against `pomlead_migration_test`.
- Apply locally by restarting only `pomlead-backend`, the same way `017` was applied.
- Do not edit `017` or any earlier revision. Do not add a merge revision.

## 7. Backend API

New router, `/api/v1/crm/enrichment`. CRM CRUD stays as it is.

- `POST /runs` with entity ids or a filter, tool set, and a credit cap. Creates the run and tasks. Returns the estimate. Does not call a provider.
- `POST /runs/{id}/start`, `POST /runs/{id}/pause`, `POST /runs/{id}/cancel`.
- `GET /runs` and `GET /runs/{id}` with progress, skip reasons, and spend.
- `GET /companies/{id}/facts` and `GET /people/{id}/facts`.
- `POST /facts/{id}/accept` and `POST /facts/{id}/reject`.
- `POST /companies/{id}/enrich` and `POST /people/{id}/enrich` create a one-entity run.
- `GET /companies/{id}/emails` and `GET /people/{id}/emails` return observations and their checks. They do not return those addresses as `primary_email`.

Accept rules:

- Protected field: the call returns 409 and the fact stays `needs_review`.
- Empty unprotected field: write the value, set provenance from the fact, leave `data_status` unchanged.
- Industry text matches an active lookup: set `industry_id`. No match: do not create a lookup; the fact stays `needs_review`.
- Email accept copies the address onto `general_email` or `primary_email` with status `unknown`, unless the latest provider check is `invalid`. `catch_all` stays `catch_all`. `valid` is copied only when the latest check is a provider verification result of `valid`. Syntax and MX never produce `valid`.
- Person accept creates the person and the company link together. Duplicate person matching is exact normalized LinkedIn URL, then exact email, then exact full name plus company. A near match becomes `needs_review` and does not create a second person.

## 8. Celery

One task, `pomlead.run_crm_enrichment_run`. The worker loads the run, walks pending tasks, and stops when status is `paused` or `cancelled`. Cancel uses the existing revoke pattern.

Each entity task is its own database transaction. A failure marks that task `failed`, stores the exception message, and continues to the next entity. It never rolls back facts already accepted by a person. It never writes a canonical CRM field.

Controls:

- concurrency setting on the run, default 2
- per-provider delay and a 429 retry with backoff, maximum 3 attempts
- hard credit cap checked before every paid call
- cache hit on `crm_provider_usage` within 30 days counts as reuse and spends 0
- skip a field when an accepted fact for that field is newer than the requested freshness window, default 30 days
- skip an entity already `running` in another active run

Logging is the task error and a short progress message. Provider payloads are truncated in `raw_json`. Secrets are not logged.

## 9. AI enrichment workflow

The agent is a planner over the tool registry, using whichever chat-completion provider is active. Cursor is not used for this path until the provider interface can run it through the same structured contract.

1. Load the company or person, links, provenance, and open proposals.
2. Build a missing-field list. Protected fields are marked conflict-only.
3. Ask the model for a tool plan as JSON: tool name, arguments taken from the record, and the field the tool might fill. Reject unknown tool names.
4. Run the tools. Tools return excerpts and URLs, not CRM writes.
5. Ask the model to extract facts from those tool results. Each fact must cite a URL that the tool actually returned. Drop a fact whose URL was not in the tool output.
6. Store the surviving facts as `proposed`. Conflicts with a protected value become `needs_review`.
7. The model cannot set `review_status = accepted`, `data_status = confirmed`, `identification_status`, or email status `valid`.

If no chat provider is active, the run still executes the selected non-AI tools and stores their raw observations. The missing model is a skip reason for the extraction step, not a failed import.

## 10. Frontend

Add an Enrichment area to the CRM. Do not restore Lead Finder, Discovery Jobs, or People Search pages.

- Company detail: Enrich, then a fact list with source, date, confidence, and Accept or Reject. Protected fields show the current value beside the proposal.
- Person detail: the same, plus email observations and each check underneath the address. The primary email field stays empty until accept.
- Bulk: select rows on the company or people list, choose tools, see the credit estimate, then start. The button stays disabled when the estimate is above the cap.
- Runs: status, progress, spent credits, failed entities, pause, cancel, and run again for failed or skipped entities.
- Review queue: facts in `needs_review`, filtered by company, person, and field.
- A rejected fact stays visible with its reason. Run again does not delete it.

Record review and identification stay the two existing controls. Enrichment adds a third, separate review on each fact.

## 11. External services

| Service | Role in Stage 3 | Already connected |
|---|---|---|
| Public website and DNS | Domain, about page, public mailbox, MX | Fetcher exists; MX does not |
| Wikidata | Country, site, and description when the entity is identifiable | Used by legacy lead enrichment |
| Hunter Email Finder | Address for a known person and domain | Yes |
| Hunter Email Verifier | Provider verification | Yes |
| Hunter Domain Search | Extra public mailboxes, capped | Yes |
| Apollo, Snov, Prospeo | Optional person discovery when Hunter and the site return nobody | Yes, unused by the CRM |
| Active chat model | Plan tools and extract cited facts | Configuration exists; completion API does not |
| SMTP probe | Off. It is unreliable on catch-all and greylisted domains, and it can violate provider terms. A later stage can add it only as an explicit method that still cannot set `valid`. | Sending credentials exist; probing does not |

Syntax check and MX check are local. They can support `unknown`. They cannot support `valid`. A catch-all provider result is stored as `catch_all` and is never promoted.

## 12. Cost for this dataset

Prices below are Hunter’s public all-in-one list on 19 Nov 2026: Free 50 credits/month, Starter $49/month for 2,000 credits, $34/month billed yearly. Finder costs 1 credit when an address is found and 0 when it is not. Verifier costs 0.5 credit for a definite result. Duplicate calls in the same Hunter billing period are free. This is a budget ceiling, not an invoice.

Baseline, which is the recommended first paid pass:

- Email Finder for 29 known people: 0–29 credits.
- Verifier for the 10 existing general company emails: about 5 credits.
- No domain-wide reveal.
- Public pages, DNS, and Wikidata: $0.
- One short JSON completion per entity on a small model, about 69 calls: usually under $5, and well under $15 even with a page excerpt in the prompt.

Worst case for that baseline is 34 Hunter credits. That fits the free Hunter plan. The realistic bill is $0 plus the small model cost, provided Domain Search is not used to reveal every address Hunter holds.

A wider pass that reveals up to two additional addresses for each of 40 companies adds up to 80 credits. That no longer fits the free plan and fits inside one Starter month. Do not buy Growth or Scale for this set.

Apollo is not in the baseline. The existing estimator uses 1 credit for a person enrichment and warns that a phone waterfall can reach about 9. Turning it on for 29 people is a separate decision because the subscription cost can exceed the credit cost.

The local cache and the 30-day skip keep a second click from buying the same lookup again.

## 13. Implementation stages

Each stage is releasable on its own and does not call the next stage’s providers.

**3A. Schema.** Revision `018`, models, and migration tests. No network. Done when one Alembic head is `018_crm_enrichment`, existing CRM counts are unchanged, and the new tables are empty.

**3B. Review without providers.** API and UI to create, accept, and reject a manual fact. Done when accepting an empty field writes it and provenance, a protected Cleveroad field returns 409, and `data_status` stays `unconfirmed`.

**3C. Public company facts.** Website, domain, and evidenced location from the public site and Wikidata, stored as proposals. Done when a company with an empty website can receive a proposal, and a company with a protected website keeps that website.

**3D. Email discovery.** Hunter finder for a known person, with the credit cap and cache. Done when a found address is an observation, the person’s `primary_email` is still empty, and a second run within the cache window adds no credit.

**3E. Verification.** Syntax, MX, and Hunter verifier. Done when catch-all remains `catch_all`, syntax never becomes `valid`, and every check is retained after a newer check.

**3F. Contact discovery.** Role-targeted person proposals from the site and, only if enabled, one people provider. Done when a new person does not appear in the CRM until accept, and an existing person is not duplicated.

**3G. AI planner.** Structured tool plan and cited extraction on the active chat provider. Done when a fact whose URL was not returned by a tool is discarded, and a run with no active chat provider still keeps the tool results.

**3H. Bulk controls.** Pause, cancel, retry failed tasks, skip fresh facts, and the credit ledger on the run page. Done when cancelling a run leaves no canonical writes and the spent-credit total matches `crm_provider_usage`.

## 14. Test strategy

- Migration test from `017` to `018` and back on `pomlead_migration_test`. Assert the Cleveroad-shaped fixture row is unchanged.
- Service tests with a fake tool registry: proposal, protected-field 409, accept of an empty field, email observation separate from `primary_email`, catch-all not promoted, duplicate person not created.
- Credit tests: cap reached before the next paid call, cache reuse costs 0, Hunter “not found” costs 0.
- AI tests: fixture tool output, a cited fact is stored, an uncited fact is discarded, no active provider skips extraction.
- Celery test with the task run in-process: one entity failure does not fail the run, cancel stops the loop.
- Frontend scenario test for accept and reject payloads.
- Browser check on the local app after 3B, 3C, and 3H: one company, one person, a two-record run, pause, and the review queue.
- No test calls Hunter, Apollo, or a live model. Provider tests stay mocked.
- Do not change the four existing people-search password failures while doing this.

## 15. Risks and recommendations

- The largest product risk is an automatic write onto the 40 imported companies. The accept step is the protection. Ship 3A and 3B before any provider.
- The largest cost risk is Domain Search under the current per-email price. Keep it off in the first pass. Show the estimate and refuse to start above the cap.
- The largest data risk is a second person for someone already imported. Match on LinkedIn, then email, then name plus company, and send weak matches to review.
- Job-title drift is expected. Store the new title as a link fact with its source date. Leave the research `relationship_type` in place.
- Two email vocabularies will get mixed if a legacy result is copied through. Map at the adapter boundary into observation plus check. Do not store `provider_discovered` or `risky` on a CRM email column.
- SMTP probing should stay off.
- AI completion needs one new method on the chat providers. Do not let each tool call the vendor HTTP API on its own the way the legacy planner does.
- Legacy jobs can keep running for old experiments. They must not gain a write path to `crm_*`.
- Agree this document before 3A. The first implementation slice is the empty enrichment schema and the manual accept path, with no external calls and no change to the imported records.

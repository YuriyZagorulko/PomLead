"""Empty CRM enrichment schema.

Adds proposal, email-observation, and provider-usage tables. Also adds two
nullable company columns. Existing CRM rows are not updated. Downgrade drops
the new tables and columns and does not rewrite provenance, emails, or links.

Revision ID: 018_crm_enrichment
Revises: 017_crm_identification
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "018_crm_enrichment"
down_revision = "017_crm_identification"
branch_labels = None
depends_on = None

_RUN_STATUS = "status IN ('pending', 'queued', 'running', 'paused', 'completed', 'failed', 'cancelled')"
_TASK_STATUS = "status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled')"
_TARGET_KIND = "target_kind IN ('company', 'person', 'mixed')"
_ENTITY_KIND = "entity_kind IN ('company', 'person')"
_REVIEW_STATUS = "review_status IN ('proposed', 'needs_review', 'accepted', 'rejected')"
_CONFIDENCE = "confidence IN ('low', 'probable', 'high')"
_OWNER_KIND = "owner_kind IN ('company', 'person')"
_OBSERVATION_STATUS = "observation_status IN ('found', 'not_found')"
_CHECK_METHOD = "method IN ('syntax', 'mx', 'provider', 'smtp')"
_CHECK_RESULT = "result IN ('valid', 'invalid', 'catch_all', 'unknown', 'error')"
_ENTITY_TARGET = (
    "(entity_kind = 'company' AND company_id IS NOT NULL AND person_id IS NULL AND entity_id = company_id) "
    "OR (entity_kind = 'person' AND person_id IS NOT NULL AND company_id IS NULL AND entity_id = person_id)"
)
_OWNER_TARGET = (
    "(owner_kind = 'company' AND company_id IS NOT NULL AND person_id IS NULL AND owner_id = company_id) "
    "OR (owner_kind = 'person' AND person_id IS NOT NULL AND company_id IS NULL AND owner_id = person_id)"
)
_LINK_TARGET = "(link_id IS NULL AND link_kind IS NULL) OR (link_id IS NOT NULL AND link_kind = 'company_person')"
_FOUND_EMAIL = (
    "(observation_status = 'found' AND email IS NOT NULL AND email <> '') "
    "OR (observation_status = 'not_found' AND email IS NULL)"
)


def upgrade() -> None:
    op.add_column("crm_companies", sa.Column("normalized_domain", sa.String(length=255), nullable=True))
    op.add_column("crm_companies", sa.Column("technologies_json", sa.Text(), nullable=True))
    op.create_index("ix_crm_companies_normalized_domain", "crm_companies", ["normalized_domain"])

    op.create_table(
        "crm_enrichment_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("status", sa.String(length=32), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("target_kind", sa.String(length=32), nullable=False),
        sa.Column("scope_json", sa.Text(), nullable=True),
        sa.Column("options_json", sa.Text(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("progress_percent", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("progress_message", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("entities_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("entities_done", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("entities_failed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("entities_skipped", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("credit_budget", sa.Numeric(12, 2), nullable=True),
        sa.Column("credits_used", sa.Numeric(12, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("cost_cap_usd", sa.Numeric(12, 2), nullable=True),
        sa.Column("cost_used_usd", sa.Numeric(12, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_RUN_STATUS, name="ck_crm_enrichment_runs_status"),
        sa.CheckConstraint(_TARGET_KIND, name="ck_crm_enrichment_runs_target_kind"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "crm_enrichment_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("person_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("skip_reason", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_TASK_STATUS, name="ck_crm_enrichment_tasks_status"),
        sa.CheckConstraint(_ENTITY_KIND, name="ck_crm_enrichment_tasks_entity_kind"),
        sa.CheckConstraint(_ENTITY_TARGET, name="ck_crm_enrichment_tasks_entity_target"),
        sa.ForeignKeyConstraint(["run_id"], ["crm_enrichment_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["crm_companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["person_id"], ["crm_people.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "entity_kind", "entity_id", name="uq_crm_enrichment_tasks_run_entity"),
    )
    op.create_index("ix_crm_enrichment_tasks_run_id", "crm_enrichment_tasks", ["run_id"])
    op.create_index("ix_crm_enrichment_tasks_company_id", "crm_enrichment_tasks", ["company_id"])
    op.create_index("ix_crm_enrichment_tasks_person_id", "crm_enrichment_tasks", ["person_id"])

    op.create_table(
        "crm_enrichment_facts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("person_id", sa.Integer(), nullable=True),
        sa.Column("link_kind", sa.String(length=32), nullable=True),
        sa.Column("link_id", sa.Integer(), nullable=True),
        sa.Column("field_name", sa.String(length=64), nullable=False),
        sa.Column("value_text", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=256), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confidence", sa.String(length=32), nullable=False),
        sa.Column("review_status", sa.String(length=32), server_default=sa.text("'proposed'"), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("task_id", sa.Integer(), nullable=True),
        sa.Column("tool_name", sa.String(length=64), nullable=True),
        sa.Column("evidence_json", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_ENTITY_KIND, name="ck_crm_enrichment_facts_entity_kind"),
        sa.CheckConstraint(_ENTITY_TARGET, name="ck_crm_enrichment_facts_entity_target"),
        sa.CheckConstraint(_REVIEW_STATUS, name="ck_crm_enrichment_facts_review_status"),
        sa.CheckConstraint(_CONFIDENCE, name="ck_crm_enrichment_facts_confidence"),
        sa.CheckConstraint(_LINK_TARGET, name="ck_crm_enrichment_facts_link_target"),
        sa.ForeignKeyConstraint(["company_id"], ["crm_companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["person_id"], ["crm_people.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["link_id"], ["crm_company_people.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["run_id"], ["crm_enrichment_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["crm_enrichment_tasks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_crm_enrichment_facts_entity_field",
        "crm_enrichment_facts",
        ["entity_kind", "entity_id", "field_name", "review_status"],
    )
    op.create_index("ix_crm_enrichment_facts_company_id", "crm_enrichment_facts", ["company_id"])
    op.create_index("ix_crm_enrichment_facts_person_id", "crm_enrichment_facts", ["person_id"])
    op.create_index("ix_crm_enrichment_facts_run_id", "crm_enrichment_facts", ["run_id"])

    op.create_table(
        "crm_email_observations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("owner_kind", sa.String(length=32), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("person_id", sa.Integer(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("discovery_source", sa.String(length=256), nullable=False),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("observation_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_OWNER_KIND, name="ck_crm_email_observations_owner_kind"),
        sa.CheckConstraint(_OBSERVATION_STATUS, name="ck_crm_email_observations_status"),
        sa.CheckConstraint(_OWNER_TARGET, name="ck_crm_email_observations_owner_target"),
        sa.CheckConstraint(_FOUND_EMAIL, name="ck_crm_email_observations_found_email"),
        sa.ForeignKeyConstraint(["company_id"], ["crm_companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["person_id"], ["crm_people.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_kind",
            "owner_id",
            "email",
            "discovery_source",
            name="uq_crm_email_observations_owner_email_source",
        ),
    )
    op.create_index("ix_crm_email_observations_company_id", "crm_email_observations", ["company_id"])
    op.create_index("ix_crm_email_observations_person_id", "crm_email_observations", ["person_id"])

    op.create_table(
        "crm_email_checks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("observation_id", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=True),
        sa.Column("result", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("raw_json", sa.Text(), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("credit_cost", sa.Numeric(8, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_CHECK_METHOD, name="ck_crm_email_checks_method"),
        sa.CheckConstraint(_CHECK_RESULT, name="ck_crm_email_checks_result"),
        sa.ForeignKeyConstraint(["observation_id"], ["crm_email_observations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crm_email_checks_observation_id", "crm_email_checks", ["observation_id"])

    op.create_table(
        "crm_provider_usage",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("cache_key", sa.String(length=512), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=True),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("person_id", sa.Integer(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_type", sa.String(length=64), nullable=True),
        sa.Column("credits", sa.Numeric(8, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("reused", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["crm_companies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["person_id"], ["crm_people.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crm_provider_usage_lookup", "crm_provider_usage", ["provider", "operation", "cache_key"])
    op.create_index("ix_crm_provider_usage_company_id", "crm_provider_usage", ["company_id"])
    op.create_index("ix_crm_provider_usage_person_id", "crm_provider_usage", ["person_id"])


def downgrade() -> None:
    op.drop_index("ix_crm_provider_usage_person_id", table_name="crm_provider_usage")
    op.drop_index("ix_crm_provider_usage_company_id", table_name="crm_provider_usage")
    op.drop_index("ix_crm_provider_usage_lookup", table_name="crm_provider_usage")
    op.drop_table("crm_provider_usage")
    op.drop_index("ix_crm_email_checks_observation_id", table_name="crm_email_checks")
    op.drop_table("crm_email_checks")
    op.drop_index("ix_crm_email_observations_person_id", table_name="crm_email_observations")
    op.drop_index("ix_crm_email_observations_company_id", table_name="crm_email_observations")
    op.drop_table("crm_email_observations")
    op.drop_index("ix_crm_enrichment_facts_run_id", table_name="crm_enrichment_facts")
    op.drop_index("ix_crm_enrichment_facts_person_id", table_name="crm_enrichment_facts")
    op.drop_index("ix_crm_enrichment_facts_company_id", table_name="crm_enrichment_facts")
    op.drop_index("ix_crm_enrichment_facts_entity_field", table_name="crm_enrichment_facts")
    op.drop_table("crm_enrichment_facts")
    op.drop_index("ix_crm_enrichment_tasks_person_id", table_name="crm_enrichment_tasks")
    op.drop_index("ix_crm_enrichment_tasks_company_id", table_name="crm_enrichment_tasks")
    op.drop_index("ix_crm_enrichment_tasks_run_id", table_name="crm_enrichment_tasks")
    op.drop_table("crm_enrichment_tasks")
    op.drop_table("crm_enrichment_runs")
    op.drop_index("ix_crm_companies_normalized_domain", table_name="crm_companies")
    op.drop_column("crm_companies", "technologies_json")
    op.drop_column("crm_companies", "normalized_domain")

"""LinkedIn outreach workspaces, members, messages, jobs, and status history.

Does not change people, employer companies, or projects.

Revision ID: 020_crm_linkedin_outreach
Revises: 019_crm_tags
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "020_crm_linkedin_outreach"
down_revision = "019_crm_tags"
branch_labels = None
depends_on = None

_STATUS = (
    "status IN ('not_contacted', 'connection_requested', 'connected', 'first_message_sent', "
    "'followup_1_sent', 'followup_2_sent', 'replied', 'interested', 'not_interested', 'do_not_contact')"
)


def upgrade() -> None:
    op.create_table(
        "crm_outreach_companies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("outreach_instructions", sa.Text(), nullable=True),
        sa.Column("followup_instructions", sa.Text(), nullable=True),
        sa.Column("followup_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("followup_stages", sa.Integer(), nullable=False, server_default=sa.text("2")),
        sa.Column("followup_days_json", sa.Text(), nullable=False, server_default=sa.text("'[3, 5]'")),
        sa.Column("mark_open_as_reached", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_table(
        "crm_outreach_members",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("outreach_company_id", sa.Integer(), sa.ForeignKey("crm_outreach_companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("person_id", sa.Integer(), sa.ForeignKey("crm_people.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'not_contacted'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("outreach_company_id", "person_id", name="uq_crm_outreach_members_company_person"),
        sa.CheckConstraint(_STATUS, name="ck_crm_outreach_members_status"),
    )
    op.create_index("ix_crm_outreach_members_company_status", "crm_outreach_members", ["outreach_company_id", "status"])
    op.create_index("ix_crm_outreach_members_person_id", "crm_outreach_members", ["person_id"])
    op.create_table(
        "crm_outreach_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("crm_outreach_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default=sa.text("'outreach'")),
        sa.Column("stage", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("source", sa.String(length=32), nullable=False, server_default=sa.text("'ai'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('outreach', 'followup')", name="ck_crm_outreach_messages_kind"),
    )
    op.create_index("ix_crm_outreach_messages_member_current", "crm_outreach_messages", ["member_id", "is_current"])
    op.create_table(
        "crm_outreach_jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("outreach_company_id", sa.Integer(), sa.ForeignKey("crm_outreach_companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default=sa.text("'outreach'")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("regenerate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("include_unverified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("selection_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("items_json", sa.Text(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("total", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("generated_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("pending_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("celery_task_id", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('outreach', 'followup')", name="ck_crm_outreach_jobs_kind"),
        sa.CheckConstraint(
            "status IN ('pending', 'queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_crm_outreach_jobs_status",
        ),
    )
    op.create_index("ix_crm_outreach_jobs_company_status", "crm_outreach_jobs", ["outreach_company_id", "status"])
    op.create_table(
        "crm_outreach_status_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("crm_outreach_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default=sa.text("'manual'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_STATUS, name="ck_crm_outreach_status_events_status"),
    )
    op.create_index("ix_crm_outreach_status_events_member", "crm_outreach_status_events", ["member_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_crm_outreach_status_events_member", table_name="crm_outreach_status_events")
    op.drop_table("crm_outreach_status_events")
    op.drop_index("ix_crm_outreach_jobs_company_status", table_name="crm_outreach_jobs")
    op.drop_table("crm_outreach_jobs")
    op.drop_index("ix_crm_outreach_messages_member_current", table_name="crm_outreach_messages")
    op.drop_table("crm_outreach_messages")
    op.drop_index("ix_crm_outreach_members_person_id", table_name="crm_outreach_members")
    op.drop_index("ix_crm_outreach_members_company_status", table_name="crm_outreach_members")
    op.drop_table("crm_outreach_members")
    op.drop_table("crm_outreach_companies")

"""Partner agencies section: agencies, contacts, outreach messages, activity, settings.

New tables only; no existing data is touched. Downgrade drops the five tables
and everything stored in them.

Revision ID: 022_partner_agencies
Revises: 021_crm_other_company_case_tag
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "022_partner_agencies"
down_revision = "021_crm_other_company_case_tag"
branch_labels = None
depends_on = None


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


# Frozen copies of app.core.partner_enums at this revision.
_SIZE_RANGES = ("1", "2-9", "10-49", "50+")
_SOURCES = ("Clutch", "LinkedIn", "Google", "Referral", "Other")
_PRIORITIES = ("A", "B", "C")
_STAGES = (
    "new", "researched", "contacted", "follow_up_1_sent", "follow_up_2_sent", "no_response", "replied",
    "call_booked", "call_done", "test_project", "partner", "not_now", "not_interested", "do_not_contact",
)
_ROLES = ("Founder", "CEO", "Head of Delivery", "Project Manager", "Other")
_EMAIL_STATUSES = ("unknown", "verified", "invalid", "bounced")
_CHANNELS = ("email", "linkedin_note", "linkedin_dm")
_STEPS = ("initial", "follow_up_1", "follow_up_2", "custom")
_MESSAGE_STATUSES = ("draft", "approved", "scheduled", "sending", "sent", "failed", "cancelled", "needs_review")
_PROVIDERS = ("cursor", "claude_code")
_ACTIVITY_TYPES = (
    "note", "stage_change", "email_sent", "email_reply", "email_bounce",
    "linkedin_request_sent", "linkedin_message_sent", "call_booked", "call_done",
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "partner_agencies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("website", sa.String(length=512), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=True),
        sa.Column("city", sa.String(length=128), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=True),
        sa.Column("size_range", sa.String(length=8), nullable=True),
        sa.Column("platforms", sa.JSON(), nullable=False),
        sa.Column("services", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=True),
        sa.Column("clutch_url", sa.String(length=512), nullable=True),
        sa.Column("linkedin_company_url", sa.String(length=512), nullable=True),
        sa.Column("general_email", sa.String(length=320), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("fit_notes", sa.Text(), nullable=True),
        sa.Column("priority", sa.String(length=1), nullable=True),
        sa.Column("stage", sa.String(length=32), nullable=False, server_default=sa.text("'new'")),
        sa.Column("email_outreach_allowed", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_action_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("domain", name="uq_partner_agencies_domain"),
        sa.CheckConstraint(_in("stage", _STAGES), name="ck_partner_agencies_stage"),
        sa.CheckConstraint("priority IS NULL OR " + _in("priority", _PRIORITIES), name="ck_partner_agencies_priority"),
        sa.CheckConstraint("size_range IS NULL OR " + _in("size_range", _SIZE_RANGES), name="ck_partner_agencies_size_range"),
        sa.CheckConstraint("source IS NULL OR " + _in("source", _SOURCES), name="ck_partner_agencies_source"),
    )
    op.create_index("ix_partner_agencies_stage", "partner_agencies", ["stage"])
    op.create_index("ix_partner_agencies_country", "partner_agencies", ["country"])
    op.create_index("ix_partner_agencies_next_action_at", "partner_agencies", ["next_action_at"])

    op.create_table(
        "partner_agency_contacts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("agency_id", sa.Integer(), sa.ForeignKey("partner_agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(length=256), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default=sa.text("'Other'")),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("email_status", sa.String(length=16), nullable=False, server_default=sa.text("'unknown'")),
        sa.Column("linkedin_url", sa.String(length=512), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("do_not_contact", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("notes", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(_in("role", _ROLES), name="ck_partner_agency_contacts_role"),
        sa.CheckConstraint(_in("email_status", _EMAIL_STATUSES), name="ck_partner_agency_contacts_email_status"),
    )
    op.create_index("ix_partner_agency_contacts_agency_id", "partner_agency_contacts", ["agency_id"])
    op.create_index("ix_partner_agency_contacts_email", "partner_agency_contacts", ["email"])
    op.create_index(
        "uq_partner_agency_contacts_primary",
        "partner_agency_contacts",
        ["agency_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
        sqlite_where=sa.text("is_primary"),
    )

    op.create_table(
        "partner_outreach_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("agency_id", sa.Integer(), sa.ForeignKey("partner_agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "contact_id", sa.Integer(), sa.ForeignKey("partner_agency_contacts.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("sequence_step", sa.String(length=16), nullable=False),
        sa.Column("variant_no", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("subject", sa.String(length=256), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("low_personalization", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("personalization_note", sa.Text(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("agent_provider", sa.String(length=16), nullable=True),
        sa.Column("generation_cost_usd", sa.Numeric(10, 4), nullable=True),
        sa.Column("sender_mailbox", sa.String(length=320), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("message_id_header", sa.String(length=512), nullable=True),
        sa.Column("in_reply_to_header", sa.String(length=512), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(_in("channel", _CHANNELS), name="ck_partner_outreach_messages_channel"),
        sa.CheckConstraint(_in("sequence_step", _STEPS), name="ck_partner_outreach_messages_step"),
        sa.CheckConstraint(_in("status", _MESSAGE_STATUSES), name="ck_partner_outreach_messages_status"),
        sa.CheckConstraint(
            "agent_provider IS NULL OR " + _in("agent_provider", _PROVIDERS), name="ck_partner_outreach_messages_provider"
        ),
    )
    op.create_index(
        "ix_partner_outreach_messages_agency", "partner_outreach_messages", ["agency_id", "channel", "sequence_step"]
    )
    op.create_index("ix_partner_outreach_messages_status", "partner_outreach_messages", ["status"])
    op.create_index("ix_partner_outreach_messages_contact_id", "partner_outreach_messages", ["contact_id"])

    op.create_table(
        "partner_agency_activities",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("agency_id", sa.Integer(), sa.ForeignKey("partner_agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "contact_id", sa.Integer(), sa.ForeignKey("partner_agency_contacts.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_in("type", _ACTIVITY_TYPES), name="ck_partner_agency_activities_type"),
    )
    op.create_index("ix_partner_agency_activities_agency", "partner_agency_activities", ["agency_id", "created_at"])
    op.create_index("ix_partner_agency_activities_type_created", "partner_agency_activities", ["type", "created_at"])
    op.create_index("ix_partner_agency_activities_contact_id", "partner_agency_activities", ["contact_id"])

    op.create_table(
        "partner_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("config", sa.JSON(), nullable=False),
        *_timestamps(),
    )


def downgrade() -> None:
    op.drop_table("partner_settings")
    op.drop_index("ix_partner_agency_activities_contact_id", table_name="partner_agency_activities")
    op.drop_index("ix_partner_agency_activities_type_created", table_name="partner_agency_activities")
    op.drop_index("ix_partner_agency_activities_agency", table_name="partner_agency_activities")
    op.drop_table("partner_agency_activities")
    op.drop_index("ix_partner_outreach_messages_contact_id", table_name="partner_outreach_messages")
    op.drop_index("ix_partner_outreach_messages_status", table_name="partner_outreach_messages")
    op.drop_index("ix_partner_outreach_messages_agency", table_name="partner_outreach_messages")
    op.drop_table("partner_outreach_messages")
    op.drop_index("uq_partner_agency_contacts_primary", table_name="partner_agency_contacts")
    op.drop_index("ix_partner_agency_contacts_email", table_name="partner_agency_contacts")
    op.drop_index("ix_partner_agency_contacts_agency_id", table_name="partner_agency_contacts")
    op.drop_table("partner_agency_contacts")
    op.drop_index("ix_partner_agencies_next_action_at", table_name="partner_agencies")
    op.drop_index("ix_partner_agencies_country", table_name="partner_agencies")
    op.drop_index("ix_partner_agencies_stage", table_name="partner_agencies")
    op.drop_table("partner_agencies")

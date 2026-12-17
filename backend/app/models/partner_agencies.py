"""Partner agencies: marketing/design agencies we offer white-label development to.

Kept separate from CRM companies. Deleting an agency or a contact deletes its
messages and activity (privacy requests), via ON DELETE CASCADE.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.partner_enums import (
    ACTIVITY_TYPES,
    AGENT_PROVIDERS,
    CHANNELS,
    CONTACT_ROLES,
    EMAIL_STATUSES,
    MESSAGE_STATUSES,
    PRIORITIES,
    SEQUENCE_STEPS,
    SIZE_RANGES,
    SOURCES,
    STAGES,
    check_in,
)
from app.database import Base
from app.models.base import TimestampMixin


class PartnerAgency(Base, TimestampMixin):
    __tablename__ = "partner_agencies"
    __table_args__ = (
        UniqueConstraint("domain", name="uq_partner_agencies_domain"),
        CheckConstraint(check_in("stage", STAGES), name="ck_partner_agencies_stage"),
        CheckConstraint("priority IS NULL OR " + check_in("priority", PRIORITIES), name="ck_partner_agencies_priority"),
        CheckConstraint("size_range IS NULL OR " + check_in("size_range", SIZE_RANGES), name="ck_partner_agencies_size_range"),
        CheckConstraint("source IS NULL OR " + check_in("source", SOURCES), name="ck_partner_agencies_source"),
        Index("ix_partner_agencies_stage", "stage"),
        Index("ix_partner_agencies_country", "country"),
        Index("ix_partner_agencies_next_action_at", "next_action_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    website: Mapped[str] = mapped_column(String(512), nullable=False)
    # Normalized host without "www." — the uniqueness key for website.
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size_range: Mapped[str | None] = mapped_column(String(8), nullable=True)
    platforms: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    services: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    clutch_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    linkedin_company_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    general_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    fit_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str | None] = mapped_column(String(1), nullable=True)
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="new", server_default=text("'new'"))
    email_outreach_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    # Partnership model keys the agency is interested in (or "unknown"), set by hand after a reply or call.
    partnership_interest: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list, server_default=text("'[]'"))
    partnership_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    contacts: Mapped[list["AgencyContact"]] = relationship(
        back_populates="agency", cascade="all, delete-orphan", passive_deletes=True, order_by="AgencyContact.id"
    )
    messages: Mapped[list["OutreachMessage"]] = relationship(
        back_populates="agency", cascade="all, delete-orphan", passive_deletes=True
    )
    activities: Mapped[list["AgencyActivity"]] = relationship(
        back_populates="agency", cascade="all, delete-orphan", passive_deletes=True
    )


class AgencyContact(Base, TimestampMixin):
    __tablename__ = "partner_agency_contacts"
    __table_args__ = (
        CheckConstraint(check_in("role", CONTACT_ROLES), name="ck_partner_agency_contacts_role"),
        CheckConstraint(check_in("email_status", EMAIL_STATUSES), name="ck_partner_agency_contacts_email_status"),
        Index("ix_partner_agency_contacts_agency_id", "agency_id"),
        Index("ix_partner_agency_contacts_email", "email"),
        # One primary contact per agency.
        Index(
            "uq_partner_agency_contacts_primary",
            "agency_id",
            unique=True,
            postgresql_where=text("is_primary"),
            sqlite_where=text("is_primary"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("partner_agencies.id", ondelete="CASCADE"), nullable=False)
    full_name: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="Other", server_default=text("'Other'"))
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    email_status: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown", server_default=text("'unknown'"))
    linkedin_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    do_not_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    agency: Mapped[PartnerAgency] = relationship(back_populates="contacts")


class OutreachMessage(Base, TimestampMixin):
    __tablename__ = "partner_outreach_messages"
    __table_args__ = (
        CheckConstraint(check_in("channel", CHANNELS), name="ck_partner_outreach_messages_channel"),
        CheckConstraint(check_in("sequence_step", SEQUENCE_STEPS), name="ck_partner_outreach_messages_step"),
        CheckConstraint(check_in("status", MESSAGE_STATUSES), name="ck_partner_outreach_messages_status"),
        CheckConstraint(
            "agent_provider IS NULL OR " + check_in("agent_provider", AGENT_PROVIDERS),
            name="ck_partner_outreach_messages_provider",
        ),
        Index("ix_partner_outreach_messages_agency", "agency_id", "channel", "sequence_step"),
        Index("ix_partner_outreach_messages_status", "status"),
        Index("ix_partner_outreach_messages_contact_id", "contact_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("partner_agencies.id", ondelete="CASCADE"), nullable=False)
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("partner_agency_contacts.id", ondelete="CASCADE"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    sequence_step: Mapped[str] = mapped_column(String(16), nullable=False)
    variant_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    subject: Mapped[str | None] = mapped_column(String(256), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft", server_default=text("'draft'"))
    low_personalization: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    personalization_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Post-generation check results, e.g. ["too_many_links"].
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    agent_provider: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Model the draft was generated with (e.g. "sonnet" or a Cursor model ID), to compare quality.
    agent_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Partnership model key the message leads with (None for connection notes).
    offer_emphasis: Mapped[str | None] = mapped_column(String(32), nullable=True)
    generation_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    # The generated text before the Humanize pass (None when the pass did not run).
    original_subject: Mapped[str | None] = mapped_column(String(256), nullable=True)
    original_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    humanize_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sender_mailbox: Mapped[str | None] = mapped_column(String(320), nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    message_id_header: Mapped[str | None] = mapped_column(String(512), nullable=True)
    in_reply_to_header: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    agency: Mapped[PartnerAgency] = relationship(back_populates="messages")
    contact: Mapped[AgencyContact | None] = relationship()


class AgencyActivity(Base):
    __tablename__ = "partner_agency_activities"
    __table_args__ = (
        CheckConstraint(check_in("type", ACTIVITY_TYPES), name="ck_partner_agency_activities_type"),
        Index("ix_partner_agency_activities_agency", "agency_id", "created_at"),
        Index("ix_partner_agency_activities_type_created", "type", "created_at"),
        Index("ix_partner_agency_activities_contact_id", "contact_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("partner_agencies.id", ondelete="CASCADE"), nullable=False)
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("partner_agency_contacts.id", ondelete="CASCADE"), nullable=True
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Set when the user has seen an inbound event (reply, bounce) in the UI.
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    agency: Mapped[PartnerAgency] = relationship(back_populates="activities")
    contact: Mapped[AgencyContact | None] = relationship()


class PartnerSettings(Base, TimestampMixin):
    """Singleton row with the section's JSON configuration (no secrets)."""

    __tablename__ = "partner_settings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


GENERATION_JOB_STATUSES = ("queued", "running", "completed", "failed", "cancelled")


class PartnerGenerationJob(Base, TimestampMixin):
    """A background batch that generates outreach drafts for a set of agencies."""

    __tablename__ = "partner_generation_jobs"
    __table_args__ = (
        CheckConstraint(check_in("status", GENERATION_JOB_STATUSES), name="ck_partner_generation_jobs_status"),
        CheckConstraint(check_in("provider", AGENT_PROVIDERS), name="ck_partner_generation_jobs_provider"),
        Index("ix_partner_generation_jobs_status", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", server_default=text("'queued'"))
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    # channels, steps, contacts, variants, skip_without_description, regenerate_message_id
    params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # One item per agency: {agency_id, status, reason?, errors[], created}
    items: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    done_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    messages_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

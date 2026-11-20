"""LinkedIn outreach workspaces. These are not employer companies."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin
from app.models.crm_foundation import CrmPerson

OUTREACH_STATUSES = (
    "not_contacted",
    "connection_requested",
    "connected",
    "first_message_sent",
    "followup_1_sent",
    "followup_2_sent",
    "replied",
    "interested",
    "not_interested",
    "do_not_contact",
)
_STATUS_CHECK = "status IN (" + ", ".join(f"'{item}'" for item in OUTREACH_STATUSES) + ")"


class CrmOutreachCompany(Base, TimestampMixin):
    __tablename__ = "crm_outreach_companies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    outreach_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    followup_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    followup_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    followup_stages: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default=text("2"))
    followup_days_json: Mapped[str] = mapped_column(Text, nullable=False, default="[3, 5]", server_default=text("'[3, 5]'"))
    mark_open_as_reached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))

    members: Mapped[list["CrmOutreachMember"]] = relationship(back_populates="outreach_company", cascade="all, delete-orphan")
    jobs: Mapped[list["CrmOutreachJob"]] = relationship(back_populates="outreach_company", cascade="all, delete-orphan")


class CrmOutreachMember(Base, TimestampMixin):
    __tablename__ = "crm_outreach_members"
    __table_args__ = (
        UniqueConstraint("outreach_company_id", "person_id", name="uq_crm_outreach_members_company_person"),
        Index("ix_crm_outreach_members_company_status", "outreach_company_id", "status"),
        Index("ix_crm_outreach_members_person_id", "person_id"),
        CheckConstraint(_STATUS_CHECK, name="ck_crm_outreach_members_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    outreach_company_id: Mapped[int] = mapped_column(ForeignKey("crm_outreach_companies.id", ondelete="CASCADE"), nullable=False)
    person_id: Mapped[int] = mapped_column(ForeignKey("crm_people.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_contacted", server_default=text("'not_contacted'"))

    outreach_company: Mapped[CrmOutreachCompany] = relationship(back_populates="members")
    person: Mapped[CrmPerson] = relationship()
    messages: Mapped[list["CrmOutreachMessage"]] = relationship(back_populates="member", cascade="all, delete-orphan")
    events: Mapped[list["CrmOutreachStatusEvent"]] = relationship(back_populates="member", cascade="all, delete-orphan")


class CrmOutreachMessage(Base):
    __tablename__ = "crm_outreach_messages"
    __table_args__ = (
        Index("ix_crm_outreach_messages_member_current", "member_id", "is_current"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("crm_outreach_members.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="outreach")
    stage: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="ai")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    member: Mapped[CrmOutreachMember] = relationship(back_populates="messages")


class CrmOutreachJob(Base, TimestampMixin):
    __tablename__ = "crm_outreach_jobs"
    __table_args__ = (Index("ix_crm_outreach_jobs_company_status", "outreach_company_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    outreach_company_id: Mapped[int] = mapped_column(ForeignKey("crm_outreach_companies.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="outreach")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    regenerate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    include_unverified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    selection_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    items_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    generated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    pending_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    celery_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    outreach_company: Mapped[CrmOutreachCompany] = relationship(back_populates="jobs")


class CrmOutreachStatusEvent(Base):
    __tablename__ = "crm_outreach_status_events"
    __table_args__ = (Index("ix_crm_outreach_status_events_member", "member_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("crm_outreach_members.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    member: Mapped[CrmOutreachMember] = relationship(back_populates="events")

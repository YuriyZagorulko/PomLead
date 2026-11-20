"""Proposed enrichment facts. These rows do not change CRM fields.

``review_status`` is the proposal review. ``confidence`` is how strong the
evidence is. Neither value is ``data_status`` or CRM provenance confidence.
Email observations record a found address. Email checks record each
verification result. Discovery and verification stay separate.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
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

from app.database import Base
from app.models.base import TimestampMixin

RUN_STATUSES = ("pending", "queued", "running", "paused", "completed", "failed", "cancelled")
TASK_STATUSES = ("pending", "running", "completed", "failed", "skipped", "cancelled")
TARGET_KINDS = ("company", "person", "mixed")
ENTITY_KINDS = ("company", "person")
REVIEW_STATUSES = ("proposed", "needs_review", "accepted", "rejected")
FACT_CONFIDENCE = ("low", "probable", "high")
LINK_KINDS = ("company_person",)
OBSERVATION_STATUSES = ("found", "not_found")
CHECK_METHODS = ("syntax", "mx", "provider", "smtp")
CHECK_RESULTS = ("valid", "invalid", "catch_all", "unknown", "error")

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
_LINK_TARGET = "(link_id IS NULL AND link_kind IS NULL) OR (link_id IS NOT NULL AND link_kind = 'company_person')"
_FOUND_EMAIL = (
    "(observation_status = 'found' AND email IS NOT NULL AND email <> '') "
    "OR (observation_status = 'not_found' AND email IS NULL)"
)


class CrmEnrichmentRun(Base, TimestampMixin):
    __tablename__ = "crm_enrichment_runs"
    __table_args__ = (
        CheckConstraint(_RUN_STATUS, name="ck_crm_enrichment_runs_status"),
        CheckConstraint(_TARGET_KIND, name="ck_crm_enrichment_runs_target_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", server_default=text("'pending'"))
    target_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    options_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    progress_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    entities_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    entities_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    entities_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    entities_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    credit_budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    credits_used: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0, server_default=text("0"))
    cost_cap_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    cost_used_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0, server_default=text("0"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tasks: Mapped[list["CrmEnrichmentTask"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class CrmEnrichmentTask(Base, TimestampMixin):
    __tablename__ = "crm_enrichment_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "entity_kind", "entity_id", name="uq_crm_enrichment_tasks_run_entity"),
        CheckConstraint(_TASK_STATUS, name="ck_crm_enrichment_tasks_status"),
        CheckConstraint(_ENTITY_KIND, name="ck_crm_enrichment_tasks_entity_kind"),
        CheckConstraint(_ENTITY_TARGET, name="ck_crm_enrichment_tasks_entity_target"),
        Index("ix_crm_enrichment_tasks_run_id", "run_id"),
        Index("ix_crm_enrichment_tasks_company_id", "company_id"),
        Index("ix_crm_enrichment_tasks_person_id", "person_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("crm_enrichment_runs.id", ondelete="CASCADE"))
    entity_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_companies.id", ondelete="CASCADE"), nullable=True
    )
    person_id: Mapped[int | None] = mapped_column(ForeignKey("crm_people.id", ondelete="CASCADE"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", server_default=text("'pending'"))
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    skip_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    run: Mapped[CrmEnrichmentRun] = relationship(back_populates="tasks")


class CrmEnrichmentFact(Base, TimestampMixin):
    __tablename__ = "crm_enrichment_facts"
    __table_args__ = (
        CheckConstraint(_ENTITY_KIND, name="ck_crm_enrichment_facts_entity_kind"),
        CheckConstraint(_ENTITY_TARGET, name="ck_crm_enrichment_facts_entity_target"),
        CheckConstraint(_REVIEW_STATUS, name="ck_crm_enrichment_facts_review_status"),
        CheckConstraint(_CONFIDENCE, name="ck_crm_enrichment_facts_confidence"),
        CheckConstraint(_LINK_TARGET, name="ck_crm_enrichment_facts_link_target"),
        Index("ix_crm_enrichment_facts_entity_field", "entity_kind", "entity_id", "field_name", "review_status"),
        Index("ix_crm_enrichment_facts_company_id", "company_id"),
        Index("ix_crm_enrichment_facts_person_id", "person_id"),
        Index("ix_crm_enrichment_facts_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    entity_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_companies.id", ondelete="CASCADE"), nullable=True
    )
    person_id: Mapped[int | None] = mapped_column(ForeignKey("crm_people.id", ondelete="CASCADE"), nullable=True)
    link_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    link_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_company_people.id", ondelete="SET NULL"), nullable=True
    )
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(256), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confidence: Mapped[str] = mapped_column(String(32), nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="proposed", server_default=text("'proposed'")
    )
    run_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_enrichment_runs.id", ondelete="SET NULL"), nullable=True
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_enrichment_tasks.id", ondelete="SET NULL"), nullable=True
    )
    tool_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    company: Mapped["CrmCompany | None"] = relationship(foreign_keys=[company_id])
    person: Mapped["CrmPerson | None"] = relationship(foreign_keys=[person_id])
    company_person_link: Mapped["CrmCompanyPerson | None"] = relationship(foreign_keys=[link_id])


class CrmEmailObservation(Base, TimestampMixin):
    __tablename__ = "crm_email_observations"
    __table_args__ = (
        UniqueConstraint(
            "owner_kind",
            "owner_id",
            "email",
            "discovery_source",
            name="uq_crm_email_observations_owner_email_source",
        ),
        CheckConstraint(_OWNER_KIND, name="ck_crm_email_observations_owner_kind"),
        CheckConstraint(_OBSERVATION_STATUS, name="ck_crm_email_observations_status"),
        CheckConstraint(_ENTITY_TARGET.replace("entity_kind", "owner_kind").replace("entity_id", "owner_id"), name="ck_crm_email_observations_owner_target"),
        CheckConstraint(_FOUND_EMAIL, name="ck_crm_email_observations_found_email"),
        Index("ix_crm_email_observations_company_id", "company_id"),
        Index("ix_crm_email_observations_person_id", "person_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    owner_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_companies.id", ondelete="CASCADE"), nullable=True
    )
    person_id: Mapped[int | None] = mapped_column(ForeignKey("crm_people.id", ondelete="CASCADE"), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    discovery_source: Mapped[str] = mapped_column(String(256), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    observation_status: Mapped[str] = mapped_column(String(32), nullable=False)

    checks: Mapped[list["CrmEmailCheck"]] = relationship(back_populates="observation", cascade="all, delete-orphan")


class CrmEmailCheck(Base):
    """One verification result. Rows are appended; discovery stays on the observation."""

    __tablename__ = "crm_email_checks"
    __table_args__ = (
        CheckConstraint(_CHECK_METHOD, name="ck_crm_email_checks_method"),
        CheckConstraint(_CHECK_RESULT, name="ck_crm_email_checks_result"),
        Index("ix_crm_email_checks_observation_id", "observation_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("crm_email_observations.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    credit_cost: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    observation: Mapped[CrmEmailObservation] = relationship(back_populates="checks")


class CrmProviderUsage(Base):
    __tablename__ = "crm_provider_usage"
    __table_args__ = (
        Index("ix_crm_provider_usage_lookup", "provider", "operation", "cache_key"),
        Index("ix_crm_provider_usage_company_id", "company_id"),
        Index("ix_crm_provider_usage_person_id", "person_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    cache_key: Mapped[str] = mapped_column(String(512), nullable=False)
    entity_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_companies.id", ondelete="SET NULL"), nullable=True
    )
    person_id: Mapped[int | None] = mapped_column(ForeignKey("crm_people.id", ondelete="SET NULL"), nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    credits: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))
    reused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

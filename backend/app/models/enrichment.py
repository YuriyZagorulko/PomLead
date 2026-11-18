from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class ContactEmail(Base, TimestampMixin):
    __tablename__ = "contact_emails"
    __table_args__ = (UniqueConstraint("email", name="uq_contact_emails_email"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320))
    email_status: Mapped[str] = mapped_column(String(32))
    discovery_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discovery_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    discovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verification_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_verification_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    audit_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class EmailVerificationHistory(Base):
    __tablename__ = "email_verification_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contact_email_id: Mapped[int | None] = mapped_column(
        ForeignKey("contact_emails.id", ondelete="SET NULL"), nullable=True
    )
    email: Mapped[str] = mapped_column(String(320), index=True)
    provider: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ContactDiscoveryJob(Base, TimestampMixin):
    __tablename__ = "contact_discovery_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_percent: Mapped[int] = mapped_column(default=0)
    progress_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    companies_count: Mapped[int] = mapped_column(default=0)
    results_count: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    results: Mapped[list["ContactDiscoveryResult"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    logs: Mapped[list["ContactDiscoveryLog"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class ContactDiscoveryResult(Base, TimestampMixin):
    __tablename__ = "contact_discovery_results"
    __table_args__ = (
        Index("ix_contact_discovery_results_job_id", "job_id"),
        Index("ix_contact_discovery_results_company_id", "company_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("contact_discovery_jobs.id", ondelete="CASCADE"))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    normalized_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    discovery_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discovery_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    email_status: Mapped[str] = mapped_column(String(32))
    verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verification_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verification_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    priority_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    priority_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    audit_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    import_status: Mapped[str] = mapped_column(String(32), default="pending")
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    person_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    is_preferred_email: Mapped[bool] = mapped_column(Boolean, default=True)
    email_finder_called: Mapped[bool] = mapped_column(Boolean, default=False)
    discovery_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    methods_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    alternate_emails_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    job: Mapped[ContactDiscoveryJob] = relationship(back_populates="results")


class ProviderApiCall(Base):
    __tablename__ = "provider_api_calls"
    __table_args__ = (Index("ix_provider_api_calls_lookup", "provider", "operation", "domain"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    provider: Mapped[str] = mapped_column(String(64))
    operation: Mapped[str] = mapped_column(String(64))
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    person_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    success: Mapped[bool] = mapped_column(Boolean)
    error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    reused: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ContactDiscoveryLog(Base):
    __tablename__ = "contact_discovery_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("contact_discovery_jobs.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    job: Mapped[ContactDiscoveryJob] = relationship(back_populates="logs")

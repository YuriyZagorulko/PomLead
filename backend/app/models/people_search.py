from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class PeopleSearchProfile(Base, TimestampMixin):
    __tablename__ = "people_search_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    jobs: Mapped[list["PeopleSearchJob"]] = relationship(back_populates="people_search_profile")


class PeopleSearchJob(Base, TimestampMixin):
    __tablename__ = "people_search_jobs"
    __table_args__ = (Index("ix_people_search_jobs_profile_id", "people_search_profile_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_percent: Mapped[int] = mapped_column(default=0)
    progress_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    results_count: Mapped[int] = mapped_column(default=0)
    people_search_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("people_search_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    people_search_profile: Mapped[PeopleSearchProfile | None] = relationship(back_populates="jobs")
    results: Mapped[list["PeopleSearchResult"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class PeopleSearchResult(Base, TimestampMixin):
    __tablename__ = "people_search_results"
    __table_args__ = (
        Index("ix_people_search_results_job_id", "job_id"),
        Index("ix_people_search_results_person_key", "person_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("people_search_jobs.id", ondelete="CASCADE"))
    person_key: Mapped[str] = mapped_column(String(128))
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    normalized_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    company_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    email_status: Mapped[str] = mapped_column(String(32), default="not_found")
    email_verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    primary_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    providers_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_attribution_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    lead_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lead_score_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    enrichment_status: Mapped[str] = mapped_column(String(32), default="search_only")
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    import_status: Mapped[str] = mapped_column(String(32), default="pending")
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    company_research_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    company_research_result_id: Mapped[int | None] = mapped_column(
        ForeignKey("people_search_company_research_results.id", ondelete="SET NULL"),
        nullable=True,
    )
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    job: Mapped[PeopleSearchJob] = relationship(back_populates="results")

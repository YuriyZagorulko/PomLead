from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class PeopleSearchCompanyResearchJob(Base, TimestampMixin):
    __tablename__ = "people_search_company_research_jobs"
    __table_args__ = (Index("ix_people_search_company_research_jobs_ps_job", "people_search_job_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    people_search_job_id: Mapped[int] = mapped_column(
        ForeignKey("people_search_jobs.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(32), default="pending")
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    total_companies: Mapped[int] = mapped_column(default=0)
    processed_companies: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    results: Mapped[list["PeopleSearchCompanyResearchResult"]] = relationship(
        back_populates="research_job", cascade="all, delete-orphan"
    )


class PeopleSearchCompanyResearchResult(Base, TimestampMixin):
    __tablename__ = "people_search_company_research_results"
    __table_args__ = (
        Index("ix_ps_company_research_job_key", "research_job_id", "company_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    research_job_id: Mapped[int] = mapped_column(
        ForeignKey("people_search_company_research_jobs.id", ondelete="CASCADE")
    )
    company_key: Mapped[str] = mapped_column(String(128))
    original_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    normalized_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    linkedin_reference_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    resolved_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    website_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    resolution_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)
    research_status: Mapped[str] = mapped_column(String(32), default="pending")
    qualification: Mapped[str | None] = mapped_column(String(32), nullable=True)
    company_fit_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    qualification_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetch_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    researched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    research_job: Mapped[PeopleSearchCompanyResearchJob] = relationship(back_populates="results")

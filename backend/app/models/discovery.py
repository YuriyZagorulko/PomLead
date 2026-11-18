from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models import Company, DiscoveryJob


class Agency(Base, TimestampMixin):
    __tablename__ = "agencies"
    __table_args__ = (UniqueConstraint("normalized_domain", name="uq_agencies_normalized_domain"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(512))
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    websites: Mapped[list[AgencyWebsite]] = relationship(back_populates="agency", cascade="all, delete-orphan")
    case_studies: Mapped[list[CaseStudy]] = relationship(back_populates="agency", cascade="all, delete-orphan")


class AgencyWebsite(Base, TimestampMixin):
    __tablename__ = "agency_websites"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(2048))
    page_type: Mapped[str | None] = mapped_column(String(64), nullable=True)

    agency: Mapped[Agency] = relationship(back_populates="websites")


class CaseStudy(Base, TimestampMixin):
    __tablename__ = "case_studies"
    __table_args__ = (UniqueConstraint("url", name="uq_case_studies_url"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    url: Mapped[str] = mapped_column(String(2048))
    project_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    agency: Mapped[Agency] = relationship(back_populates="case_studies")
    customers: Mapped[list[CaseStudyCustomer]] = relationship(
        back_populates="case_study", cascade="all, delete-orphan"
    )


class CaseStudyCustomer(Base, TimestampMixin):
    __tablename__ = "case_study_customers"
    __table_args__ = (
        UniqueConstraint("case_study_id", "normalized_domain", name="uq_case_study_customer_domain"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_study_id: Mapped[int] = mapped_column(ForeignKey("case_studies.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    customer_name: Mapped[str] = mapped_column(String(512))
    customer_website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    source_url: Mapped[str] = mapped_column(String(2048))
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

    case_study: Mapped[CaseStudy] = relationship(back_populates="customers")
    company: Mapped[Company | None] = relationship()


class DiscoverySourceRecord(Base, TimestampMixin):
    __tablename__ = "discovery_source_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("discovery_jobs.id", ondelete="CASCADE"), index=True)
    source_type: Mapped[str] = mapped_column(String(64))
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[str] = mapped_column(String(32))
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    items_found: Mapped[int] = mapped_column(Integer, default=0)

    job: Mapped[DiscoveryJob] = relationship(back_populates="source_records")


class DiscoveryJobResult(Base, TimestampMixin):
    __tablename__ = "discovery_job_results"
    __table_args__ = (Index("ix_discovery_job_results_job_id", "job_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("discovery_jobs.id", ondelete="CASCADE"))
    source_type: Mapped[str] = mapped_column(String(64))
    agency_id: Mapped[int | None] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True)
    case_study_id: Mapped[int | None] = mapped_column(ForeignKey("case_studies.id", ondelete="SET NULL"), nullable=True)
    agency_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    customer_name: Mapped[str] = mapped_column(String(512))
    customer_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    case_study_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    project_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    existing_company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    import_status: Mapped[str] = mapped_column(String(32), default="pending")
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    qualification_status: Mapped[str] = mapped_column(String(32), default="raw_candidate")
    evidence_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    relationship_confirmed: Mapped[bool] = mapped_column(default=False)
    extraction_confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)

    job: Mapped[DiscoveryJob] = relationship(back_populates="results")

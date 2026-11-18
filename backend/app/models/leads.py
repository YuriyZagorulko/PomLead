from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class LeadProvenanceRecord(Base):
    __tablename__ = "lead_provenance_records"
    __table_args__ = (Index("ix_lead_provenance_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[int] = mapped_column(Integer)
    source_type: Mapped[str] = mapped_column(String(64))
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    discovery_job_id: Mapped[int | None] = mapped_column(
        ForeignKey("discovery_jobs.id", ondelete="SET NULL"), nullable=True
    )
    lead_search_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("lead_search_profiles.id", ondelete="SET NULL"), nullable=True
    )
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LeadSearchCompanyLink(Base):
    __tablename__ = "lead_search_company_links"
    __table_args__ = (
        UniqueConstraint(
            "lead_search_profile_id",
            "company_id",
            name="uq_lead_search_company_links_profile_company",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    lead_search_profile_id: Mapped[int] = mapped_column(
        ForeignKey("lead_search_profiles.id", ondelete="CASCADE")
    )
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    discovery_job_id: Mapped[int | None] = mapped_column(
        ForeignKey("discovery_jobs.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

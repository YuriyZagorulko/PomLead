"""Foundation CRM records: companies, projects, people, and lookups.

Legacy lead-generation tables stay in place for the existing discovery and AI
code. These tables are the new CRM and do not replace those models in place.

``provenance_json`` stores field-level evidence and is the only provenance
mechanism on these records:
{"field": {"source": "", "source_url": "", "checked_at": "", "confidence": ""}}.
``checked_at`` is the source date. ``custom_fields_json`` is for user-defined fields.
``data_status`` is the CRM review flag, confirmed or unconfirmed.
``identification_status`` is a separate research flag: confirmed, probable,
anonymous, or not_a_client. Identifying a record does not review it.
An email address and its verification status stay together. A stored address
is unknown until a status is set explicitly. It is never implied to be valid.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class CrmLookupValue(Base, TimestampMixin):
    __tablename__ = "crm_lookup_values"
    __table_args__ = (
        UniqueConstraint("kind", "slug", name="uq_crm_lookup_values_kind_slug"),
        Index("ix_crm_lookup_values_kind", "kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(128))
    slug: Mapped[str] = mapped_column(String(128))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class CrmCompany(Base, TimestampMixin):
    __tablename__ = "crm_companies"
    __table_args__ = (
        Index("ix_crm_companies_name", "name"),
        Index("ix_crm_companies_country", "country"),
        Index("ix_crm_companies_company_type_id", "company_type_id"),
        Index("ix_crm_companies_industry_id", "industry_id"),
        Index("ix_crm_companies_identification_status", "identification_status"),
        Index("ix_crm_companies_normalized_domain", "normalized_domain"),
        CheckConstraint(
            "identification_status IN ('confirmed', 'probable', 'anonymous', 'not_a_client')",
            name="ck_crm_companies_identification_status",
        ),
        CheckConstraint(
            "general_email_status IN ('valid', 'invalid', 'catch_all', 'unknown', 'not_found')",
            name="ck_crm_companies_general_email_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(512))
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_activity: Mapped[str | None] = mapped_column(Text, nullable=True)
    company_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_lookup_values.id", ondelete="SET NULL"), nullable=True
    )
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_lookup_values.id", ondelete="SET NULL"), nullable=True
    )
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    founded_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    employee_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    employee_range: Mapped[str | None] = mapped_column(String(64), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    technologies_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    general_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    general_email_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="not_found", server_default=text("'not_found'")
    )
    additional_emails_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(256), nullable=True)
    data_status: Mapped[str] = mapped_column(String(32), default="unconfirmed")
    identification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="anonymous", server_default=text("'anonymous'")
    )
    sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    company_type: Mapped[CrmLookupValue | None] = relationship(foreign_keys=[company_type_id])
    industry: Mapped[CrmLookupValue | None] = relationship(foreign_keys=[industry_id])
    people_links: Mapped[list["CrmCompanyPerson"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    project_links: Mapped[list["CrmCompanyProject"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    tag_links: Mapped[list["CrmCompanyTag"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class CrmProject(Base, TimestampMixin):
    __tablename__ = "crm_projects"
    __table_args__ = (
        Index("ix_crm_projects_name", "name"),
        Index("ix_crm_projects_project_type_id", "project_type_id"),
        Index("ix_crm_projects_industry_id", "industry_id"),
        Index("ix_crm_projects_status_id", "status_id"),
        Index("ix_crm_projects_identification_status", "identification_status"),
        CheckConstraint(
            "identification_status IN ('confirmed', 'probable', 'anonymous', 'not_a_client')",
            name="ck_crm_projects_identification_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    project_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_lookup_values.id", ondelete="SET NULL"), nullable=True
    )
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_lookup_values.id", ondelete="SET NULL"), nullable=True
    )
    technologies_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_id: Mapped[int | None] = mapped_column(
        ForeignKey("crm_lookup_values.id", ondelete="SET NULL"), nullable=True
    )
    launch_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(256), nullable=True)
    data_status: Mapped[str] = mapped_column(String(32), default="unconfirmed")
    identification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="anonymous", server_default=text("'anonymous'")
    )
    sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    project_type: Mapped[CrmLookupValue | None] = relationship(foreign_keys=[project_type_id])
    industry: Mapped[CrmLookupValue | None] = relationship(foreign_keys=[industry_id])
    status: Mapped[CrmLookupValue | None] = relationship(foreign_keys=[status_id])
    company_links: Mapped[list["CrmCompanyProject"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    people_links: Mapped[list["CrmProjectPerson"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    tag_links: Mapped[list["CrmProjectTag"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class CrmPerson(Base, TimestampMixin):
    __tablename__ = "crm_people"
    __table_args__ = (
        Index("ix_crm_people_full_name", "full_name"),
        Index("ix_crm_people_country", "country"),
        Index("ix_crm_people_job_title", "job_title"),
        Index("ix_crm_people_primary_email", "primary_email"),
        CheckConstraint(
            "primary_email_status IN ('valid', 'invalid', 'catch_all', 'unknown', 'not_found')",
            name="ck_crm_people_primary_email_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    full_name: Mapped[str] = mapped_column(String(256))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    responsibilities: Mapped[str | None] = mapped_column(Text, nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    primary_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    primary_email_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="not_found", server_default=text("'not_found'")
    )
    additional_emails_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(256), nullable=True)
    data_status: Mapped[str] = mapped_column(String(32), default="unconfirmed")
    sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    company_links: Mapped[list["CrmCompanyPerson"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )
    project_links: Mapped[list["CrmProjectPerson"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )
    tag_links: Mapped[list["CrmPersonTag"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )


class CrmCompanyPerson(Base):
    __tablename__ = "crm_company_people"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_crm_company_people_dedupe"),
        Index("ix_crm_company_people_company_id", "company_id"),
        Index("ix_crm_company_people_person_id", "person_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("crm_companies.id", ondelete="CASCADE"))
    person_id: Mapped[int] = mapped_column(ForeignKey("crm_people.id", ondelete="CASCADE"))
    job_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    department: Mapped[str | None] = mapped_column(String(128), nullable=True)
    relationship_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(1024))

    company: Mapped[CrmCompany] = relationship(back_populates="people_links")
    person: Mapped[CrmPerson] = relationship(back_populates="company_links")


class CrmCompanyProject(Base):
    __tablename__ = "crm_company_projects"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_crm_company_projects_dedupe"),
        Index("ix_crm_company_projects_company_id", "company_id"),
        Index("ix_crm_company_projects_project_id", "project_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("crm_companies.id", ondelete="CASCADE"))
    project_id: Mapped[int] = mapped_column(ForeignKey("crm_projects.id", ondelete="CASCADE"))
    relationship_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(1024))

    company: Mapped[CrmCompany] = relationship(back_populates="project_links")
    project: Mapped[CrmProject] = relationship(back_populates="company_links")


class CrmProjectPerson(Base):
    __tablename__ = "crm_project_people"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_crm_project_people_dedupe"),
        Index("ix_crm_project_people_project_id", "project_id"),
        Index("ix_crm_project_people_person_id", "person_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("crm_projects.id", ondelete="CASCADE"))
    person_id: Mapped[int] = mapped_column(ForeignKey("crm_people.id", ondelete="CASCADE"))
    role: Mapped[str | None] = mapped_column(String(256), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(1024))

    project: Mapped[CrmProject] = relationship(back_populates="people_links")
    person: Mapped[CrmPerson] = relationship(back_populates="project_links")

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import EmailStatus, LeadStatus
from app.database import Base
from app.models.ai import AIProviderSetting
from app.models.base import TimestampMixin


class Tag(Base, TimestampMixin):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("name", name="tags_name_key"),
        UniqueConstraint("slug", name="tags_slug_key"),
        Index("ix_tags_name", "name"),
        Index("ix_tags_slug", "slug"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128))
    slug: Mapped[str] = mapped_column(String(64))

    companies: Mapped[list["Company"]] = relationship(secondary="company_tags", back_populates="tags")
    contacts: Mapped[list["Contact"]] = relationship(secondary="contact_tags", back_populates="tags")


class CompanyTag(Base):
    __tablename__ = "company_tags"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)


class ContactTag(Base):
    __tablename__ = "contact_tags"

    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)


class Company(Base, TimestampMixin):
    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("normalized_domain", name="uq_companies_normalized_domain"),
        Index("ix_companies_lead_status", "lead_status"),
        Index("ix_companies_country", "country"),
        Index("ix_companies_industry", "industry"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(512), index=True)
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(256), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    company_size: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_urls: Mapped[str | None] = mapped_column(Text, nullable=True)
    discovery_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lead_status: Mapped[str] = mapped_column(String(32), default=LeadStatus.NEW.value)
    ai_evaluation: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevance_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    qualification_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    outreach_readiness: Mapped[str | None] = mapped_column(String(32), nullable=True)
    possible_software_needs: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    manually_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    first_discovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    linkedin_company_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    enrichment_status: Mapped[str] = mapped_column(String(32), default="not_enriched", index=True)
    last_enrichment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    domain_confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)
    domain_resolution_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    enrichment_detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    contacts: Mapped[list["Contact"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    tags: Mapped[list["Tag"]] = relationship(secondary="company_tags", back_populates="companies")


class Contact(Base, TimestampMixin):
    __tablename__ = "contacts"
    __table_args__ = (
        Index("ix_contacts_email", "email"),
        Index("ix_contacts_email_status", "email"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    email_source: Mapped[str | None] = mapped_column(String(256), nullable=True)
    email_status: Mapped[str] = mapped_column(String(32), default=EmailStatus.UNKNOWN.value)
    last_verification_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    suppressed: Mapped[bool] = mapped_column(Boolean, default=False)
    normalized_role: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    priority_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    priority_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual_lock: Mapped[bool] = mapped_column(Boolean, default=False)
    do_not_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone_source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    discovery_confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discovery_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_urls: Mapped[str | None] = mapped_column(Text, nullable=True)
    linkedin_verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    employment_verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    company: Mapped["Company | None"] = relationship(back_populates="contacts")
    tags: Mapped[list["Tag"]] = relationship(secondary="contact_tags", back_populates="contacts")


class IntegrationSetting(Base, TimestampMixin):
    __tablename__ = "integration_settings"
    __table_args__ = (
        UniqueConstraint("kind", name="integration_settings_kind_key"),
        Index("ix_integration_settings_kind", "kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    encrypted_secrets: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_test_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_test_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DiscoveryJob(Base, TimestampMixin):
    __tablename__ = "discovery_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    search_query: Mapped[str | None] = mapped_column(Text, nullable=True)
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_percent: Mapped[int] = mapped_column(default=0)
    progress_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    companies_found: Mapped[int] = mapped_column(default=0)
    agencies_found: Mapped[int] = mapped_column(default=0)
    case_studies_found: Mapped[int] = mapped_column(default=0)
    customers_found: Mapped[int] = mapped_column(default=0)
    raw_candidates_found: Mapped[int] = mapped_column(default=0)
    qualified_customers_found: Mapped[int] = mapped_column(default=0)
    brave_queries_executed: Mapped[int] = mapped_column(default=0)
    brave_unique_domains: Mapped[int] = mapped_column(default=0)
    lead_search_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("lead_search_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    agent_plan_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_detail: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_log_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lead_search_profile: Mapped["LeadSearchProfile | None"] = relationship(  # noqa: F821
        back_populates="jobs"
    )
    results: Mapped[list["DiscoveryJobResult"]] = relationship(  # noqa: F821
        back_populates="job", cascade="all, delete-orphan"
    )
    source_records: Mapped[list["DiscoverySourceRecord"]] = relationship(  # noqa: F821
        back_populates="job", cascade="all, delete-orphan"
    )


from app.models.discovery import (  # noqa: E402
    Agency,
    AgencyWebsite,
    CaseStudy,
    CaseStudyCustomer,
    DiscoveryJobResult,
    DiscoverySourceRecord,
)
from app.models.enrichment import (  # noqa: E402
    ContactDiscoveryJob,
    ContactDiscoveryLog,
    ContactDiscoveryResult,
    ContactEmail,
    EmailVerificationHistory,
    ProviderApiCall,
)
from app.models.lead_search import LeadSearchProfile  # noqa: E402
from app.models.people_search import PeopleSearchJob, PeopleSearchProfile, PeopleSearchResult  # noqa: F401
from app.models.company_research import (  # noqa: F401
    PeopleSearchCompanyResearchJob,
    PeopleSearchCompanyResearchResult,
)
from app.models.crm_foundation import (  # noqa: E402, F401
    CrmCompany,
    CrmCompanyPerson,
    CrmCompanyProject,
    CrmLookupValue,
    CrmPerson,
    CrmProject,
    CrmProjectPerson,
)
from app.models.crm_outreach import (  # noqa: E402, F401
    CrmOutreachCompany,
    CrmOutreachJob,
    CrmOutreachMember,
    CrmOutreachMessage,
    CrmOutreachStatusEvent,
)
from app.models.crm_tags import CrmCompanyTag, CrmPersonTag, CrmProjectTag, CrmTag  # noqa: E402, F401
from app.models.crm_enrichment import (  # noqa: E402, F401
    CrmEmailCheck,
    CrmEmailObservation,
    CrmEnrichmentFact,
    CrmEnrichmentRun,
    CrmEnrichmentTask,
    CrmProviderUsage,
)
from app.models.partner_agencies import (  # noqa: E402, F401
    AgencyActivity,
    AgencyContact,
    OutreachMessage,
    PartnerAgency,
    PartnerGenerationJob,
    PartnerSettings,
)

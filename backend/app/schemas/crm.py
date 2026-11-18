from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import EmailStatus, LeadStatus


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str


class CompanyBase(BaseModel):
    name: str = Field(min_length=1, max_length=512)
    website: str | None = None
    country: str | None = None
    city: str | None = None
    industry: str | None = None
    description: str | None = None
    company_size: str | None = None
    source_urls: str | None = None
    lead_status: LeadStatus = LeadStatus.NEW
    notes: str | None = None
    tag_names: list[str] = Field(default_factory=list)


class CompanyCreate(CompanyBase):
    pass


class CompanyUpdate(BaseModel):
    name: str | None = None
    website: str | None = None
    country: str | None = None
    city: str | None = None
    industry: str | None = None
    description: str | None = None
    company_size: str | None = None
    source_urls: str | None = None
    lead_status: LeadStatus | None = None
    notes: str | None = None
    tag_names: list[str] | None = None


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    website: str | None
    normalized_domain: str | None
    country: str | None
    city: str | None
    industry: str | None
    description: str | None
    company_size: str | None
    source_urls: str | None
    discovery_date: datetime | None
    lead_status: str
    ai_evaluation: str | None
    notes: str | None
    enrichment_status: str = "not_enriched"
    last_enrichment_at: datetime | None = None
    domain_confidence: str | None = None
    domain_resolution_status: str | None = None
    created_at: datetime
    updated_at: datetime
    tags: list[TagOut] = Field(default_factory=list)


class ContactBase(BaseModel):
    company_id: int | None = None
    first_name: str | None = None
    last_name: str | None = None
    job_title: str | None = None
    linkedin_url: str | None = None
    email: str | None = None
    email_source: str | None = None
    email_status: EmailStatus = EmailStatus.UNKNOWN
    notes: str | None = None
    tag_names: list[str] = Field(default_factory=list)


class ContactCreate(ContactBase):
    pass


class ContactUpdate(BaseModel):
    company_id: int | None = None
    first_name: str | None = None
    last_name: str | None = None
    job_title: str | None = None
    linkedin_url: str | None = None
    email: str | None = None
    email_source: str | None = None
    email_status: EmailStatus | None = None
    notes: str | None = None
    tag_names: list[str] | None = None
    suppressed: bool | None = None


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int | None
    first_name: str | None
    last_name: str | None
    job_title: str | None
    linkedin_url: str | None
    email: str | None
    email_source: str | None
    email_status: str
    last_verification_date: datetime | None
    notes: str | None
    suppressed: bool
    normalized_role: str | None = None
    linkedin_verification_status: str | None = None
    employment_verification_status: str | None = None
    phone: str | None = None
    discovery_confidence: str | None = None
    created_at: datetime
    updated_at: datetime
    tags: list[TagOut] = Field(default_factory=list)
    company_name: str | None = None


class PaginatedCompanies(BaseModel):
    items: list[CompanyOut]
    total: int
    page: int
    page_size: int


class PaginatedContacts(BaseModel):
    items: list[ContactOut]
    total: int
    page: int
    page_size: int


class DashboardStats(BaseModel):
    total_companies: int
    total_contacts: int
    total_emails: int
    verified_emails: int
    leads_by_country: list[dict[str, str | int]]
    leads_by_industry: list[dict[str, str | int]]
    leads_by_status: list[dict[str, str | int]]
    recent_discovery_jobs: list[dict[str, str | int | None]]
    campaign_stats: dict[str, int | str]

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DiscoveryJobCreate(BaseModel):
    name: str | None = None
    search_query: str = ""
    target_countries: list[str] = Field(default_factory=list)
    source_types: list[str] = Field(default_factory=list)
    max_agencies: int = Field(default=10, ge=1, le=50)
    max_pages: int = Field(default=30, ge=1, le=200)
    industry: str | None = None
    min_case_study_age_days: int | None = Field(default=None, ge=0)
    seed_urls: list[str] = Field(default_factory=list)
    auto_start: bool = False


class DiscoveryJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    status: str
    search_query: str | None
    config: dict
    error_message: str | None
    progress_percent: int
    progress_message: str | None
    agencies_found: int
    case_studies_found: int
    customers_found: int
    raw_candidates_found: int = 0
    qualified_customers_found: int = 0
    companies_found: int
    brave_queries_executed: int = 0
    brave_unique_domains: int = 0
    lead_search_profile_id: int | None = None
    lead_search_profile_name: str | None = None
    celery_task_id: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaginatedDiscoveryJobs(BaseModel):
    items: list[DiscoveryJobOut]
    total: int
    page: int
    page_size: int


class DiscoveryResultOut(BaseModel):
    id: int
    job_id: int
    source_type: str
    agency_name: str | None
    discovered_via: str | None = None
    customer_name: str
    customer_domain: str | None
    customer_website: str | None
    case_study_url: str | None
    project_description: str | None
    source_excerpt: str | None
    evidence_type: str | None = None
    evidence_text: str | None = None
    qualification_status: str | None = None
    importable_as_target_company: bool = True
    published_at: datetime | None
    discovered_at: datetime
    existing_company_id: int | None
    crm_status: str
    import_status: str


class DiscoveryImportResponse(BaseModel):
    imported: int
    linked_existing: int
    rejected: int = 0
    company_ids: list[int] = Field(default_factory=list)


class PaginatedDiscoveryResults(BaseModel):
    items: list[DiscoveryResultOut]
    total: int
    page: int
    page_size: int


class DiscoveryImportRequest(BaseModel):
    result_ids: list[int] = Field(min_length=1)

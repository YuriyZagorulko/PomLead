from datetime import datetime

from pydantic import BaseModel, Field


class PeopleSearchJobCreate(BaseModel):
    name: str | None = None
    people_search_profile_id: int | None = None
    query_text: str = Field(min_length=3)
    providers: list[str] = Field(default_factory=lambda: ["prospeo", "hunter"])
    target_roles: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    company_domains: list[str] = Field(default_factory=list)
    company_size_min: int | None = None
    company_size_max: int | None = None
    technologies: list[str] = Field(default_factory=list)
    max_results_per_provider: int = Field(default=25, ge=1, le=50)
    max_enrichment_records: int = Field(default=25, ge=1, le=100)
    verify_emails: bool = True
    auto_start: bool = True


class PeopleSearchJobProgressOut(BaseModel):
    current_stage: str
    found_count: int = 0
    processed_count: int = 0
    provider_statuses: dict[str, str] = Field(default_factory=dict)
    last_updated_at: str | None = None


class PeopleSearchJobOut(BaseModel):
    id: int
    name: str
    status: str
    config: dict
    error_message: str | None
    progress_percent: int
    progress_message: str | None
    progress: PeopleSearchJobProgressOut
    results_count: int
    celery_task_id: str | None
    people_search_profile_id: int | None = None
    people_search_profile_name: str | None = None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PeopleSearchConfig(BaseModel):
    query_text: str = Field(min_length=3)
    providers: list[str] = Field(default_factory=lambda: ["prospeo"])
    target_roles: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    company_domains: list[str] = Field(default_factory=list)
    company_size_min: int | None = None
    company_size_max: int | None = None
    technologies: list[str] = Field(default_factory=list)
    max_results_per_provider: int = Field(default=25, ge=1, le=50)
    max_enrichment_records: int = Field(default=25, ge=1, le=100)
    verify_emails: bool = True
    auto_company_research: bool = False
    icp_profile_id: str = "pomvix_default"
    target_industries: list[str] = Field(default_factory=list)
    excluded_company_types: list[str] = Field(default_factory=list)
    geography_restrictions: list[str] = Field(default_factory=list)
    target_company_size: str | None = None
    min_fit_score: int | None = Field(default=None, ge=0, le=100)


class PeopleSearchProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    config: PeopleSearchConfig


class PeopleSearchProfileUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = None
    config: PeopleSearchConfig | None = None


class PeopleSearchProfileOut(BaseModel):
    id: int
    name: str
    description: str
    config: PeopleSearchConfig
    created_at: datetime
    updated_at: datetime
    jobs_count: int = 0
    last_run_at: datetime | None = None
    last_run_status: str | None = None
    last_run_results_count: int | None = None


class PeopleSearchRunRequest(BaseModel):
    auto_start: bool = True
    confirm_providers: bool = False


class PaginatedPeopleSearchJobs(BaseModel):
    items: list[PeopleSearchJobOut]
    total: int
    page: int
    page_size: int


class PeopleSearchResultOut(BaseModel):
    id: int
    job_id: int
    person_key: str
    first_name: str | None
    last_name: str | None
    full_name: str | None
    job_title: str | None
    normalized_role: str | None
    company_name: str | None
    company_domain: str | None
    country: str | None
    linkedin_url: str | None
    email: str | None
    email_status: str
    email_verification_status: str | None
    providers: list[str] = Field(default_factory=list)
    lead_score: int | None
    lead_score_explanation: str | None
    enrichment_status: str
    import_status: str
    company_id: int | None
    contact_id: int | None
    company_fit_score: int | None = None
    company_qualification: str | None = None
    company_research_status: str | None = None
    company_research_result_id: int | None = None
    discovered_at: datetime
    enriched_at: datetime | None = None


class PaginatedPeopleSearchResults(BaseModel):
    items: list[PeopleSearchResultOut]
    total: int
    page: int
    page_size: int


class PeopleSearchEnrichmentEstimate(BaseModel):
    result_ids: list[int] = Field(min_length=1)
    provider_ids: list[str] | None = None


class PeopleSearchEnrichmentEstimateOut(BaseModel):
    estimated_credits: dict[str, float]
    estimate_notes: str | None = None
    result_count: int


class PeopleSearchEnrichmentRequest(BaseModel):
    result_ids: list[int] = Field(min_length=1)
    user_confirmed: bool = False
    provider_ids: list[str] | None = None


class PeopleSearchEnrichmentResponse(BaseModel):
    enriched: int
    credits_used: dict[str, float]
    errors: list[str]


class PeopleSearchImportRequest(BaseModel):
    result_ids: list[int] = Field(min_length=1)


class ProviderStatusOut(BaseModel):
    provider: str
    enabled: bool
    configured: bool
    has_secrets: bool
    capabilities: dict[str, bool]
    last_test_status: str | None
    last_test_message: str | None
    health_ok: bool
    health_message: str | None
    usage: dict | None = None

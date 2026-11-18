from datetime import datetime

from pydantic import BaseModel, Field


class ContactDiscoveryJobCreate(BaseModel):
    name: str | None = None
    company_ids: list[int] = Field(min_length=1)
    target_roles: list[str] = Field(default_factory=list)
    providers: list[str] = Field(default_factory=lambda: ["hunter"])
    use_public_website: bool = True
    verify_emails: bool = True
    use_hunter_domain_search: bool = False
    force_refresh: bool = False
    auto_start: bool = True


class ContactDiscoveryJobOut(BaseModel):
    id: int
    name: str
    status: str
    config: dict
    error_message: str | None
    progress_percent: int
    progress_message: str | None
    companies_count: int
    results_count: int
    celery_task_id: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaginatedContactDiscoveryJobs(BaseModel):
    items: list[ContactDiscoveryJobOut]
    total: int
    page: int
    page_size: int


class ContactDiscoveryResultOut(BaseModel):
    id: int
    job_id: int
    company_id: int
    company_name: str | None = None
    first_name: str | None
    last_name: str | None
    job_title: str | None
    normalized_role: str | None
    email: str | None
    linkedin_url: str | None
    discovery_provider: str | None
    discovery_method: str | None
    source_url: str | None
    email_status: str
    verification_status: str | None
    verification_score: int | None
    priority_score: int | None
    priority_explanation: str | None
    import_status: str
    contact_id: int | None
    discovered_at: datetime
    audit_json: str | None = None
    person_key: str | None = None
    is_preferred_email: bool = True
    email_finder_called: bool = False
    discovery_outcome: str | None = None
    methods_used: str | None = None
    alternate_emails_json: str | None = None
    verification_provider: str | None = None
    verified_at: datetime | None = None


class PaginatedContactDiscoveryResults(BaseModel):
    items: list[ContactDiscoveryResultOut]
    total: int
    page: int
    page_size: int


class ContactDiscoveryImportRequest(BaseModel):
    result_ids: list[int] = Field(min_length=1)

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CompanyResearchProgressOut(BaseModel):
    current_stage: str
    current_stage_label: str
    current_company: str | None = None
    total_companies: int = 0
    processed_companies: int = 0
    successful: int = 0
    failed: int = 0
    needs_review: int = 0
    strong_fit: int = 0
    potential_fit: int = 0
    last_updated_at: str | None = None


class CompanyResearchJobOut(BaseModel):
    id: int
    people_search_job_id: int
    status: str
    error_message: str | None
    celery_task_id: str | None
    total_companies: int
    processed_companies: int
    progress: CompanyResearchProgressOut
    config: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CompanyResearchCompanyOut(BaseModel):
    id: int
    research_job_id: int
    company_key: str
    original_name: str | None
    normalized_name: str | None
    country: str | None
    linkedin_reference_url: str | None
    resolved_domain: str | None
    website_url: str | None
    resolution_method: str | None
    resolution_confidence: str | None
    research_status: str
    qualification: str | None
    company_fit_score: int | None
    qualification_detail: dict[str, Any] = Field(default_factory=dict)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    fetch_summary: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None
    researched_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaginatedCompanyResearchCompanies(BaseModel):
    items: list[CompanyResearchCompanyOut]
    total: int
    page: int
    page_size: int


class CompanyResearchAnalyzeRequest(BaseModel):
    force_rerun: bool = False

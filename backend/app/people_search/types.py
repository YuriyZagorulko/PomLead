from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class PersonSearchCriteria:
    """Structured filters shared across B2B people providers."""

    query_text: str | None = None
    job_titles: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    industries: list[str] = field(default_factory=list)
    company_domains: list[str] = field(default_factory=list)
    company_names: list[str] = field(default_factory=list)
    company_size_min: int | None = None
    company_size_max: int | None = None
    technologies: list[str] = field(default_factory=list)
    page: int = 1
    per_page: int = 25


@dataclass
class ProviderPersonHit:
    provider: str
    provider_person_id: str | None
    first_name: str | None
    last_name: str | None
    full_name: str | None
    job_title: str | None
    company_name: str | None
    company_domain: str | None
    country: str | None = None
    linkedin_url: str | None = None
    email: str | None = None
    email_status: str = "not_found"
    email_verification_status: str | None = None
    source_url: str | None = None
    raw_reference: dict[str, Any] = field(default_factory=dict)
    searched_at: datetime | None = None


@dataclass
class EmailHit:
    email: str
    email_status: str
    verification_status: str | None = None
    verification_score: int | None = None
    source_provider: str = ""
    source_method: str = ""
    is_generic: bool = False
    audit: dict[str, Any] = field(default_factory=dict)


@dataclass
class EmailVerification:
    email: str
    status: str
    score: int | None = None
    provider_status: str | None = None
    audit: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderOperationResult:
    ok: bool
    error_code: str | None = None
    message: str | None = None
    data: Any = None
    credits_estimated: float | None = None
    credits_used: float | None = None


@dataclass
class ProviderSearchSlice:
    provider: str
    ok: bool
    people: list[ProviderPersonHit] = field(default_factory=list)
    error_code: str | None = None
    message: str | None = None
    credits_used: float = 0.0
    credits_estimated: float | None = None
    requests_count: int = 0
    skipped: bool = False


@dataclass
class UnifiedPersonCandidate:
    person_key: str
    first_name: str | None
    last_name: str | None
    full_name: str | None
    job_title: str | None
    company_name: str | None
    company_domain: str | None
    country: str | None
    linkedin_url: str | None
    email: str | None
    email_status: str
    email_verification_status: str | None
    providers: list[str] = field(default_factory=list)
    provider_records: list[dict[str, Any]] = field(default_factory=list)
    lead_score: int | None = None
    lead_score_explanation: str | None = None
    enrichment_status: str = "search_only"
    last_verified_at: datetime | None = None

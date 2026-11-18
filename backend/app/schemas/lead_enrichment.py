from __future__ import annotations

from pydantic import BaseModel, Field

from app.lead_enrichment.orchestrator import EnrichmentReport


class EnrichmentBatchRequest(BaseModel):
    company_ids: list[int] = Field(min_length=1)
    use_hunter: bool = True
    verify_emails: bool = True
    force_refresh: bool = False


class EnrichmentPersonOut(BaseModel):
    name: str
    title: str | None = None
    normalized_role: str | None = None
    linkedin_url: str | None = None
    linkedin_status: str | None = None
    email: str | None = None
    email_verification: str | None = None
    employment_status: str | None = None
    sources: list[str] = Field(default_factory=list)


class CompanyEnrichmentOut(BaseModel):
    company_id: int
    company_name: str
    website: str | None = None
    enrichment_status: str
    decision_makers: int = 0
    linkedin_count: int = 0
    email_count: int = 0
    verified_email_count: int = 0
    phone_count: int = 0
    resolution: dict = Field(default_factory=dict)
    people: list[EnrichmentPersonOut] = Field(default_factory=list)
    sources_tried: list[str] = Field(default_factory=list)
    notes: str = ""

    @classmethod
    def from_report(cls, report: EnrichmentReport) -> CompanyEnrichmentOut:
        return cls(
            company_id=report.company_id,
            company_name=report.company_name,
            website=report.website,
            enrichment_status=report.status,
            decision_makers=report.decision_makers,
            linkedin_count=report.linkedin_count,
            email_count=report.email_count,
            verified_email_count=report.verified_email_count,
            phone_count=report.phone_count,
            resolution=report.resolution,
            people=[EnrichmentPersonOut(**p) for p in report.people],
            sources_tried=report.sources_tried,
            notes=report.notes,
        )

from __future__ import annotations

from dataclasses import asdict

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database_sync import SessionLocal
from app.lead_enrichment.orchestrator import enrich_companies_batch, enrich_lead_company
from app.schemas.lead_enrichment import CompanyEnrichmentOut, EnrichmentBatchRequest
from app.services.companies import load_company


async def enrich_company(session: AsyncSession, company_id: int, *, force_refresh: bool = False) -> CompanyEnrichmentOut:
    company = await load_company(session, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    sync = SessionLocal()
    try:
        report = enrich_lead_company(sync, company_id, force_refresh=force_refresh)
        return CompanyEnrichmentOut.from_report(report)
    finally:
        sync.close()


async def enrich_companies(session: AsyncSession, data: EnrichmentBatchRequest) -> list[CompanyEnrichmentOut]:
    sync = SessionLocal()
    try:
        reports = enrich_companies_batch(
            sync,
            data.company_ids,
            use_hunter=data.use_hunter,
            verify_emails=data.verify_emails,
            force_refresh=data.force_refresh,
        )
        return [CompanyEnrichmentOut.from_report(r) for r in reports]
    finally:
        sync.close()

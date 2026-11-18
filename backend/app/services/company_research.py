from __future__ import annotations

import json
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.company_research.progress import STAGE_LABELS
from app.company_research.trigger import enqueue_company_research
from app.core.enums import DiscoveryJobStatus
from app.database_sync import SessionLocal
from app.models.company_research import PeopleSearchCompanyResearchJob, PeopleSearchCompanyResearchResult
from app.models.people_search import PeopleSearchJob, PeopleSearchResult
from app.schemas.company_research import (
    CompanyResearchAnalyzeRequest,
    CompanyResearchCompanyOut,
    CompanyResearchJobOut,
    CompanyResearchProgressOut,
    PaginatedCompanyResearchCompanies,
)


def _progress_out(cfg: dict) -> CompanyResearchProgressOut:
    raw = cfg.get("progress") if isinstance(cfg.get("progress"), dict) else {}
    stats = cfg.get("stats") if isinstance(cfg.get("stats"), dict) else {}
    stage = raw.get("current_stage") or "queued"
    return CompanyResearchProgressOut(
        current_stage=stage,
        current_stage_label=STAGE_LABELS.get(stage, stage.replace("_", " ")),
        current_company=raw.get("current_company"),
        total_companies=int(stats.get("total_companies") or 0),
        processed_companies=int(stats.get("processed_companies") or 0),
        successful=int(stats.get("successful") or 0),
        failed=int(stats.get("failed") or 0),
        needs_review=int(stats.get("needs_review") or 0),
        strong_fit=int(stats.get("strong_fit") or 0),
        potential_fit=int(stats.get("potential_fit") or 0),
        last_updated_at=raw.get("last_updated_at"),
    )


def _research_job_out(row: PeopleSearchCompanyResearchJob) -> CompanyResearchJobOut:
    cfg = json.loads(row.config_json or "{}")
    return CompanyResearchJobOut(
        id=row.id,
        people_search_job_id=row.people_search_job_id,
        status=row.status,
        error_message=row.error_message,
        celery_task_id=row.celery_task_id,
        total_companies=row.total_companies,
        processed_companies=row.processed_companies,
        progress=_progress_out(cfg),
        config=cfg,
        started_at=row.started_at,
        finished_at=row.finished_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _company_out(row: PeopleSearchCompanyResearchResult) -> CompanyResearchCompanyOut:
    qual = json.loads(row.qualification_json) if row.qualification_json else {}
    evidence = json.loads(row.evidence_json) if row.evidence_json else []
    fetch_summary = json.loads(row.fetch_summary_json) if row.fetch_summary_json else {}
    return CompanyResearchCompanyOut(
        id=row.id,
        research_job_id=row.research_job_id,
        company_key=row.company_key,
        original_name=row.original_name,
        normalized_name=row.normalized_name,
        country=row.country,
        linkedin_reference_url=row.linkedin_reference_url,
        resolved_domain=row.resolved_domain,
        website_url=row.website_url,
        resolution_method=row.resolution_method,
        resolution_confidence=row.resolution_confidence,
        research_status=row.research_status,
        qualification=row.qualification,
        company_fit_score=row.company_fit_score,
        qualification_detail=qual,
        evidence=evidence,
        fetch_summary=fetch_summary,
        error_message=row.error_message,
        researched_at=row.researched_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def get_latest_research_job(session: AsyncSession, people_search_job_id: int) -> CompanyResearchJobOut | None:
    row = (
        await session.execute(
            select(PeopleSearchCompanyResearchJob)
            .where(PeopleSearchCompanyResearchJob.people_search_job_id == people_search_job_id)
            .order_by(PeopleSearchCompanyResearchJob.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return _research_job_out(row) if row else None


async def analyze_companies(
    session: AsyncSession, people_search_job_id: int, data: CompanyResearchAnalyzeRequest
) -> CompanyResearchJobOut:
    ps_job = await session.get(PeopleSearchJob, people_search_job_id)
    if not ps_job:
        raise HTTPException(status_code=404, detail="People search job not found")
    if ps_job.status != DiscoveryJobStatus.COMPLETED.value:
        raise HTTPException(status_code=400, detail="People search job must be completed")
    sync = SessionLocal()
    try:
        research_id = enqueue_company_research(sync, people_search_job_id, force=data.force_rerun)
    finally:
        sync.close()
    if research_id is None:
        raise HTTPException(status_code=400, detail="Could not start company research")
    row = (
        await session.execute(
            select(PeopleSearchCompanyResearchJob).where(PeopleSearchCompanyResearchJob.id == research_id)
        )
    ).scalar_one()
    return _research_job_out(row)


async def list_companies(
    session: AsyncSession,
    people_search_job_id: int,
    *,
    page: int = 1,
    page_size: int = 50,
    qualification: str | None = None,
    research_status: str | None = None,
    sort: str = "company_fit_score",
) -> PaginatedCompanyResearchCompanies:
    job = (
        await session.execute(
            select(PeopleSearchCompanyResearchJob)
            .where(PeopleSearchCompanyResearchJob.people_search_job_id == people_search_job_id)
            .order_by(PeopleSearchCompanyResearchJob.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if not job:
        return PaginatedCompanyResearchCompanies(items=[], total=0, page=page, page_size=page_size)

    q = select(PeopleSearchCompanyResearchResult).where(
        PeopleSearchCompanyResearchResult.research_job_id == job.id
    )
    count_q = select(func.count(PeopleSearchCompanyResearchResult.id)).where(
        PeopleSearchCompanyResearchResult.research_job_id == job.id
    )
    if qualification == "not_researched":
        return PaginatedCompanyResearchCompanies(items=[], total=0, page=page, page_size=page_size)
    if qualification:
        q = q.where(PeopleSearchCompanyResearchResult.qualification == qualification)
        count_q = count_q.where(PeopleSearchCompanyResearchResult.qualification == qualification)
    if research_status:
        q = q.where(PeopleSearchCompanyResearchResult.research_status == research_status)
        count_q = count_q.where(PeopleSearchCompanyResearchResult.research_status == research_status)

    total = (await session.execute(count_q)).scalar_one()
    order = PeopleSearchCompanyResearchResult.company_fit_score.desc().nullslast()
    if sort == "qualification":
        order = PeopleSearchCompanyResearchResult.qualification.asc().nullsfirst()
    rows = (
        await session.execute(q.order_by(order).offset((page - 1) * page_size).limit(page_size))
    ).scalars().all()
    return PaginatedCompanyResearchCompanies(
        items=[_company_out(r) for r in rows], total=total, page=page, page_size=page_size
    )


async def get_company(
    session: AsyncSession, people_search_job_id: int, company_result_id: int
) -> CompanyResearchCompanyOut:
    job = (
        await session.execute(
            select(PeopleSearchCompanyResearchJob)
            .where(PeopleSearchCompanyResearchJob.people_search_job_id == people_search_job_id)
            .order_by(PeopleSearchCompanyResearchJob.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="No company research job")
    row = (
        await session.execute(
            select(PeopleSearchCompanyResearchResult).where(
                PeopleSearchCompanyResearchResult.id == company_result_id,
                PeopleSearchCompanyResearchResult.research_job_id == job.id,
            )
        )
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Company research result not found")
    return _company_out(row)


async def list_people_for_company(
    session: AsyncSession, people_search_job_id: int, company_result_id: int
) -> list[dict]:
    rows = (
        await session.execute(
            select(PeopleSearchResult).where(
                PeopleSearchResult.job_id == people_search_job_id,
                PeopleSearchResult.company_research_result_id == company_result_id,
            )
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "full_name": r.full_name,
            "job_title": r.job_title,
            "lead_score": r.lead_score,
            "email": r.email,
            "email_status": r.email_status,
            "enrichment_status": r.enrichment_status,
        }
        for r in rows
    ]

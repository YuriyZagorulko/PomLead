from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import DiscoveryJobStatus, DiscoverySourceType
from app.discovery.registry import list_source_metadata
from app.discovery.types import JobConfig
from app.models import DiscoveryJob
from app.models.discovery import DiscoveryJobResult
from app.discovery.source_attribution import discovery_source_label, is_target_company_import_row
from app.schemas.discovery import (
    DiscoveryImportRequest,
    DiscoveryImportResponse,
    DiscoveryJobCreate,
    DiscoveryJobOut,
    DiscoveryResultOut,
    PaginatedDiscoveryJobs,
    PaginatedDiscoveryResults,
)
from app.tasks.discovery import run_discovery_job_task


def _job_config_payload(data: DiscoveryJobCreate) -> dict:
    return JobConfig(
        search_query=data.search_query,
        target_countries=data.target_countries,
        source_types=data.source_types or [DiscoverySourceType.AGENCY_CASE_STUDY.value],
        max_agencies=data.max_agencies,
        max_pages=data.max_pages,
        industry=data.industry,
        min_case_study_age_days=data.min_case_study_age_days,
        seed_urls=data.seed_urls,
    ).to_dict()


def job_to_out(job: DiscoveryJob) -> DiscoveryJobOut:
    config = json.loads(job.config_json) if job.config_json else {}
    profile_name = job.lead_search_profile.name if job.lead_search_profile else None
    return DiscoveryJobOut(
        id=job.id,
        name=job.name,
        status=job.status,
        search_query=job.search_query,
        config=config,
        error_message=job.error_message,
        progress_percent=job.progress_percent,
        progress_message=job.progress_message,
        agencies_found=job.agencies_found,
        case_studies_found=job.case_studies_found,
        customers_found=job.customers_found,
        raw_candidates_found=getattr(job, "raw_candidates_found", 0) or 0,
        qualified_customers_found=getattr(job, "qualified_customers_found", 0) or 0,
        companies_found=job.companies_found,
        brave_queries_executed=job.brave_queries_executed or 0,
        brave_unique_domains=job.brave_unique_domains or 0,
        lead_search_profile_id=job.lead_search_profile_id,
        lead_search_profile_name=profile_name,
        celery_task_id=job.celery_task_id,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _job_query():
    return select(DiscoveryJob).options(selectinload(DiscoveryJob.lead_search_profile))


async def list_jobs(
    session: AsyncSession,
    page: int = 1,
    page_size: int = 25,
    *,
    lead_search_profile_id: int | None = None,
) -> PaginatedDiscoveryJobs:
    count_q = select(func.count(DiscoveryJob.id))
    if lead_search_profile_id is not None:
        count_q = count_q.where(DiscoveryJob.lead_search_profile_id == lead_search_profile_id)
    total = (await session.execute(count_q)).scalar_one()
    q = _job_query().order_by(DiscoveryJob.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    if lead_search_profile_id is not None:
        q = q.where(DiscoveryJob.lead_search_profile_id == lead_search_profile_id)
    rows = (await session.execute(q)).scalars().all()
    return PaginatedDiscoveryJobs(
        items=[job_to_out(j) for j in rows], total=total, page=page, page_size=page_size
    )


async def list_jobs_for_profile(session: AsyncSession, profile_id: int) -> PaginatedDiscoveryJobs:
    return await list_jobs(session, page=1, page_size=100, lead_search_profile_id=profile_id)


async def create_job(session: AsyncSession, data: DiscoveryJobCreate) -> DiscoveryJobOut:
    name = data.name or f"Discovery: {data.search_query[:80] or 'manual'}"
    config = _job_config_payload(data)
    job = DiscoveryJob(
        name=name,
        status=DiscoveryJobStatus.PENDING.value,
        search_query=data.search_query,
        config_json=json.dumps(config),
    )
    session.add(job)
    await session.flush()
    return job_to_out(job)


async def get_job(session: AsyncSession, job_id: int) -> DiscoveryJobOut:
    q = _job_query().where(DiscoveryJob.id == job_id)
    job = (await session.execute(q)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job_to_out(job)


async def start_job(session: AsyncSession, job_id: int) -> DiscoveryJobOut:
    job = await session.get(DiscoveryJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    stale_queued = (
        job.status == DiscoveryJobStatus.QUEUED.value
        and job.started_at is None
        and job.finished_at is None
    )
    if not stale_queued and job.status not in (
        DiscoveryJobStatus.PENDING.value,
        DiscoveryJobStatus.FAILED.value,
        DiscoveryJobStatus.CANCELLED.value,
    ):
        raise HTTPException(status_code=400, detail=f"Cannot start job in status {job.status}")

    job.status = DiscoveryJobStatus.QUEUED.value
    job.progress_message = "Queued"
    job.error_message = None
    await session.flush()
    # Commit before Celery enqueue so the worker's DB session can load the job row.
    await session.commit()

    try:
        task = run_discovery_job_task.delay(job.id)
    except Exception as exc:
        job.status = DiscoveryJobStatus.FAILED.value
        job.error_message = f"Failed to enqueue discovery task: {exc}"[:4000]
        job.finished_at = datetime.now(timezone.utc)
        job.progress_message = "Failed to enqueue"
        await session.flush()
        await session.commit()
        raise HTTPException(status_code=503, detail=job.error_message) from exc

    job.celery_task_id = task.id
    await session.flush()
    await session.refresh(job)
    return job_to_out(job)


async def cancel_job(session: AsyncSession, job_id: int) -> DiscoveryJobOut:
    from app.core.enums import DiscoveryJobStatus as St

    job = await session.get(DiscoveryJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.status = St.CANCELLED.value
    job.finished_at = datetime.now(timezone.utc)
    job.progress_message = "Cancelled by user"
    if job.celery_task_id:
        run_discovery_job_task.app.control.revoke(job.celery_task_id, terminate=True)
    return job_to_out(job)


async def list_job_results(
    session: AsyncSession, job_id: int, page: int = 1, page_size: int = 50
) -> PaginatedDiscoveryResults:
    job = await session.get(DiscoveryJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    count_q = select(func.count(DiscoveryJobResult.id)).where(DiscoveryJobResult.job_id == job_id)
    total = (await session.execute(count_q)).scalar_one()
    q = (
        select(DiscoveryJobResult)
        .where(DiscoveryJobResult.job_id == job_id)
        .order_by(DiscoveryJobResult.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await session.execute(q)).scalars().all()
    items = [result_to_out(r) for r in rows]
    return PaginatedDiscoveryResults(items=items, total=total, page=page, page_size=page_size)


def result_to_out(r: DiscoveryJobResult) -> DiscoveryResultOut:
    crm_status = "existing" if r.existing_company_id else "new"
    discovered_via = discovery_source_label(
        agency_name=r.agency_name,
        case_study_url=r.case_study_url,
    )
    importable = is_target_company_import_row(
        customer_name=r.customer_name,
        customer_domain=r.customer_domain,
        case_study_url=r.case_study_url,
        agency_name=r.agency_name,
        qualification_status=r.qualification_status,
        relationship_confirmed=r.relationship_confirmed,
    )
    return DiscoveryResultOut(
        id=r.id,
        job_id=r.job_id,
        source_type=r.source_type,
        agency_name=r.agency_name,
        discovered_via=discovered_via,
        customer_name=r.customer_name,
        customer_domain=r.customer_domain,
        customer_website=r.customer_website,
        case_study_url=r.case_study_url,
        project_description=r.project_description,
        source_excerpt=r.source_excerpt,
        evidence_type=r.evidence_type,
        evidence_text=r.evidence_text,
        qualification_status=r.qualification_status,
        importable_as_target_company=importable,
        published_at=r.published_at,
        discovered_at=r.discovered_at,
        existing_company_id=r.existing_company_id,
        crm_status=crm_status,
        import_status=r.import_status,
    )


async def import_results(session: AsyncSession, data: DiscoveryImportRequest) -> dict[str, int]:
    from app.discovery.persistence import import_job_results
    from app.database_sync import SessionLocal

    sync = SessionLocal()
    try:
        return import_job_results(sync, data.result_ids)
    finally:
        sync.close()


async def list_sources() -> list[dict[str, str]]:
    return list_source_metadata()

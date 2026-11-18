from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import DiscoveryJobStatus
from app.database_sync import SessionLocal
from app.models.company_research import PeopleSearchCompanyResearchResult
from app.models.people_search import PeopleSearchJob, PeopleSearchResult
from app.people_search.enrichment import estimate_for_people
from app.people_search.factory import PEOPLE_PROVIDER_IDS, list_available_people_providers, provider_status
from app.people_search.orchestrator import UnifiedPeopleSearchService
from app.people_search.planner import plan_criteria_from_description
from app.people_search.persist import import_people_search_results
from app.people_search.progress import STAGE_QUEUED, progress_from_config
from app.people_search.runner import _person_from_row, run_people_search_enrichment, run_people_search_job
from app.schemas.people_search import (
    PaginatedPeopleSearchJobs,
    PaginatedPeopleSearchResults,
    PeopleSearchEnrichmentEstimate,
    PeopleSearchEnrichmentEstimateOut,
    PeopleSearchEnrichmentRequest,
    PeopleSearchEnrichmentResponse,
    PeopleSearchImportRequest,
    PeopleSearchJobCreate,
    PeopleSearchJobOut,
    PeopleSearchJobProgressOut,
    PeopleSearchResultOut,
    ProviderStatusOut,
)
from app.tasks.people_search import run_people_search_job_task

QUEUE_START_TIMEOUT_SECONDS = int(os.getenv("POMLEAD_PEOPLE_SEARCH_QUEUE_TIMEOUT", "180"))


def _job_out(job: PeopleSearchJob) -> PeopleSearchJobOut:
    cfg = json.loads(job.config_json) if job.config_json else {}
    profile_name = job.people_search_profile.name if job.people_search_profile else None
    prog = progress_from_config(cfg)
    if job.status in (DiscoveryJobStatus.COMPLETED.value, DiscoveryJobStatus.FAILED.value):
        prog["found_count"] = job.results_count
    return PeopleSearchJobOut(
        id=job.id,
        name=job.name,
        status=job.status,
        config=cfg,
        error_message=job.error_message,
        progress_percent=job.progress_percent,
        progress_message=job.progress_message,
        progress=PeopleSearchJobProgressOut(**prog),
        results_count=job.results_count,
        celery_task_id=job.celery_task_id,
        people_search_profile_id=job.people_search_profile_id,
        people_search_profile_name=profile_name,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _job_query():
    return select(PeopleSearchJob).options(selectinload(PeopleSearchJob.people_search_profile))


async def _reconcile_stale_job(session: AsyncSession, job: PeopleSearchJob) -> PeopleSearchJob:
    if job.started_at is not None:
        return job
    if job.status not in (
        DiscoveryJobStatus.PENDING.value,
        DiscoveryJobStatus.QUEUED.value,
    ):
        return job
    age = datetime.now(timezone.utc) - job.updated_at
    if age < timedelta(seconds=QUEUE_START_TIMEOUT_SECONDS):
        return job
    job.status = DiscoveryJobStatus.FAILED.value
    job.finished_at = datetime.now(timezone.utc)
    job.error_message = (
        "Search job never started in the worker (still queued with no progress). "
        "This can happen if the worker ran before the job was committed, or Celery is unavailable. "
        "Use Run again to re-queue — previous job results are unchanged."
    )[:4000]
    job.progress_message = "Failed to start"
    cfg = json.loads(job.config_json or "{}")
    cfg.setdefault("progress", {})
    cfg["progress"]["current_stage"] = "failed"
    cfg["progress"]["last_updated_at"] = datetime.now(timezone.utc).isoformat()
    job.config_json = json.dumps(cfg)
    await session.flush()
    return job


async def list_provider_status(session: AsyncSession) -> list[ProviderStatusOut]:
    sync = SessionLocal()
    try:
        items = [ProviderStatusOut(**provider_status(sync, pid)) for pid in PEOPLE_PROVIDER_IDS]
    finally:
        sync.close()
    return items


async def list_jobs(
    session: AsyncSession,
    page: int = 1,
    page_size: int = 25,
    *,
    people_search_profile_id: int | None = None,
) -> PaginatedPeopleSearchJobs:
    count_q = select(func.count(PeopleSearchJob.id))
    if people_search_profile_id is not None:
        count_q = count_q.where(PeopleSearchJob.people_search_profile_id == people_search_profile_id)
    total = (await session.execute(count_q)).scalar_one()
    q = _job_query().order_by(PeopleSearchJob.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    if people_search_profile_id is not None:
        q = q.where(PeopleSearchJob.people_search_profile_id == people_search_profile_id)
    rows = (await session.execute(q)).scalars().all()
    return PaginatedPeopleSearchJobs(items=[_job_out(j) for j in rows], total=total, page=page, page_size=page_size)


def _build_job_config(data: PeopleSearchJobCreate, *, warnings: list[str], missing: list[str]) -> dict:
    return {
        "query_text": data.query_text,
        "providers": data.providers or ["prospeo", "hunter"],
        "target_roles": data.target_roles,
        "countries": data.countries,
        "industries": data.industries,
        "company_domains": data.company_domains,
        "company_size_min": data.company_size_min,
        "company_size_max": data.company_size_max,
        "technologies": data.technologies,
        "max_results_per_provider": data.max_results_per_provider,
        "max_enrichment_records": data.max_enrichment_records,
        "verify_emails": data.verify_emails,
        "filter_warnings": warnings,
        "providers_unavailable": missing,
        "progress": {
            "current_stage": STAGE_QUEUED,
            "found_count": 0,
            "processed_count": 0,
            "provider_statuses": {},
            "last_updated_at": datetime.now(timezone.utc).isoformat(),
        },
    }


async def create_job(session: AsyncSession, data: PeopleSearchJobCreate) -> PeopleSearchJobOut:
    sync = SessionLocal()
    try:
        selected = data.providers or ["prospeo", "hunter"]
        available = list_available_people_providers(sync, selected)
        if not available:
            raise HTTPException(
                status_code=400,
                detail="No selected people providers are enabled and configured. Check Integration settings.",
            )
        missing = [p for p in selected if p not in {a.provider_id for a in available}]
        criteria = plan_criteria_from_description(
            data.query_text,
            target_roles=data.target_roles,
            countries=data.countries,
            industries=data.industries,
            company_domains=data.company_domains,
            company_size_min=data.company_size_min,
            company_size_max=data.company_size_max,
            technologies=data.technologies,
            per_page=data.max_results_per_provider,
        )
        warnings = UnifiedPeopleSearchService(available).filter_warnings(criteria)
    finally:
        sync.close()

    config = _build_job_config(data, warnings=warnings, missing=missing)
    job = PeopleSearchJob(
        name=data.name or data.query_text[:120],
        status=DiscoveryJobStatus.PENDING.value,
        config_json=json.dumps(config),
        people_search_profile_id=data.people_search_profile_id,
    )
    session.add(job)
    await session.flush()
    if data.auto_start:
        return await start_job(session, job.id)
    q = _job_query().where(PeopleSearchJob.id == job.id)
    row = (await session.execute(q)).scalar_one()
    return _job_out(row)


async def get_job(session: AsyncSession, job_id: int) -> PeopleSearchJobOut:
    q = _job_query().where(PeopleSearchJob.id == job_id)
    job = (await session.execute(q)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job = await _reconcile_stale_job(session, job)
    await session.refresh(job)
    return _job_out(job)


async def start_job(session: AsyncSession, job_id: int) -> PeopleSearchJobOut:
    job = await session.get(PeopleSearchJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    stale_queued = (
        job.status in (DiscoveryJobStatus.PENDING.value, DiscoveryJobStatus.QUEUED.value)
        and job.started_at is None
        and job.finished_at is None
    )
    if not stale_queued and job.status not in (
        DiscoveryJobStatus.PENDING.value,
        DiscoveryJobStatus.FAILED.value,
        DiscoveryJobStatus.QUEUED.value,
    ):
        q = _job_query().where(PeopleSearchJob.id == job_id)
        row = (await session.execute(q)).scalar_one()
        return _job_out(row)

    use_inline = os.getenv("POMLEAD_INLINE_JOBS", "").lower() in ("1", "true", "yes") or os.getenv(
        "POMLEAD_MOCK_PROVIDERS", ""
    ).lower() in ("1", "true", "yes")
    if use_inline:
        sync = SessionLocal()
        try:
            run_people_search_job(sync, job_id)
        finally:
            sync.close()
        q = _job_query().where(PeopleSearchJob.id == job_id)
        row = (await session.execute(q)).scalar_one()
        return _job_out(row)

    job.status = DiscoveryJobStatus.QUEUED.value
    job.progress_message = "Queued"
    job.error_message = None
    job.finished_at = None
    cfg = json.loads(job.config_json or "{}")
    cfg.setdefault("progress", {})
    cfg["progress"]["current_stage"] = STAGE_QUEUED
    cfg["progress"]["last_updated_at"] = datetime.now(timezone.utc).isoformat()
    job.config_json = json.dumps(cfg)
    await session.flush()
    await session.commit()

    try:
        task = run_people_search_job_task.delay(job_id)
    except Exception as exc:
        job.status = DiscoveryJobStatus.FAILED.value
        job.error_message = f"Failed to enqueue people search task: {exc}"[:4000]
        job.finished_at = datetime.now(timezone.utc)
        job.progress_message = "Failed to enqueue"
        await session.flush()
        await session.commit()
        raise HTTPException(status_code=503, detail=job.error_message) from exc

    job.celery_task_id = task.id
    await session.flush()
    q = _job_query().where(PeopleSearchJob.id == job_id)
    row = (await session.execute(q)).scalar_one()
    return _job_out(row)


async def list_results(
    session: AsyncSession,
    job_id: int,
    *,
    page: int = 1,
    page_size: int = 50,
    provider: str | None = None,
    min_score: int | None = None,
    company_qualification: str | None = None,
) -> PaginatedPeopleSearchResults:
    q = select(PeopleSearchResult).where(PeopleSearchResult.job_id == job_id)
    count_q = select(func.count(PeopleSearchResult.id)).where(PeopleSearchResult.job_id == job_id)
    if min_score is not None:
        q = q.where(PeopleSearchResult.lead_score >= min_score)
        count_q = count_q.where(PeopleSearchResult.lead_score >= min_score)
    if provider:
        q = q.where(PeopleSearchResult.providers_json.contains(f'"{provider}"'))
        count_q = count_q.where(PeopleSearchResult.providers_json.contains(f'"{provider}"'))
    if company_qualification == "not_researched":
        q = q.where(PeopleSearchResult.company_research_result_id.is_(None))
        count_q = count_q.where(PeopleSearchResult.company_research_result_id.is_(None))
    elif company_qualification:
        q = q.join(
            PeopleSearchCompanyResearchResult,
            PeopleSearchResult.company_research_result_id == PeopleSearchCompanyResearchResult.id,
        ).where(PeopleSearchCompanyResearchResult.qualification == company_qualification)
        count_q = count_q.join(
            PeopleSearchCompanyResearchResult,
            PeopleSearchResult.company_research_result_id == PeopleSearchCompanyResearchResult.id,
        ).where(PeopleSearchCompanyResearchResult.qualification == company_qualification)
    total = (await session.execute(count_q)).scalar_one()
    rows = (
        await session.execute(
            q.order_by(PeopleSearchResult.lead_score.desc().nullslast())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    research_ids = [r.company_research_result_id for r in rows if r.company_research_result_id]
    research_by_id: dict[int, PeopleSearchCompanyResearchResult] = {}
    if research_ids:
        research_rows = (
            await session.execute(
                select(PeopleSearchCompanyResearchResult).where(
                    PeopleSearchCompanyResearchResult.id.in_(research_ids)
                )
            )
        ).scalars().all()
        research_by_id = {r.id: r for r in research_rows}
    return PaginatedPeopleSearchResults(
        items=[_result_out(r, research_by_id) for r in rows], total=total, page=page, page_size=page_size
    )


async def estimate_enrichment(session: AsyncSession, job_id: int, data: PeopleSearchEnrichmentEstimate) -> PeopleSearchEnrichmentEstimateOut:
    rows = (
        await session.execute(select(PeopleSearchResult).where(PeopleSearchResult.id.in_(data.result_ids)))
    ).scalars().all()
    people = [_person_from_row(r) for r in rows]
    cfg = json.loads((await session.get(PeopleSearchJob, job_id)).config_json or "{}") if job_id else {}
    provider_ids = data.provider_ids or cfg.get("providers") or list(PEOPLE_PROVIDER_IDS)
    est = estimate_for_people(people, provider_ids)
    notes = est.pop("notes", None) if isinstance(est.get("notes"), str) else None
    est.pop("estimate_quality", None)
    numeric = {k: float(v) for k, v in est.items() if k != "total" and isinstance(v, (int, float))}
    numeric["total"] = float(est.get("total", 0))
    return PeopleSearchEnrichmentEstimateOut(estimated_credits=numeric, estimate_notes=notes, result_count=len(rows))


async def enrich_results(session: AsyncSession, job_id: int, data: PeopleSearchEnrichmentRequest) -> PeopleSearchEnrichmentResponse:
    if not data.user_confirmed:
        raise HTTPException(status_code=400, detail="Set user_confirmed=true to consume provider credits.")
    sync = SessionLocal()
    try:
        payload = run_people_search_enrichment(sync, job_id, data.result_ids, user_confirmed=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        sync.close()
    return PeopleSearchEnrichmentResponse(**payload)


async def import_results(session: AsyncSession, data: PeopleSearchImportRequest) -> dict[str, int]:
    sync = SessionLocal()
    try:
        return import_people_search_results(sync, data.result_ids)
    finally:
        sync.commit()
        sync.close()


def _result_out(
    row: PeopleSearchResult,
    research_by_id: dict[int, PeopleSearchCompanyResearchResult] | None = None,
) -> PeopleSearchResultOut:
    providers = json.loads(row.providers_json) if row.providers_json else []
    cr = None
    if research_by_id and row.company_research_result_id:
        cr = research_by_id.get(row.company_research_result_id)
    return PeopleSearchResultOut(
        id=row.id,
        job_id=row.job_id,
        person_key=row.person_key,
        first_name=row.first_name,
        last_name=row.last_name,
        full_name=row.full_name,
        job_title=row.job_title,
        normalized_role=row.normalized_role,
        company_name=row.company_name,
        company_domain=row.company_domain,
        country=row.country,
        linkedin_url=row.linkedin_url,
        email=row.email,
        email_status=row.email_status,
        email_verification_status=row.email_verification_status,
        providers=providers,
        lead_score=row.lead_score,
        lead_score_explanation=row.lead_score_explanation,
        enrichment_status=row.enrichment_status,
        import_status=row.import_status,
        company_id=row.company_id,
        contact_id=row.contact_id,
        company_fit_score=cr.company_fit_score if cr else None,
        company_qualification=cr.qualification if cr else None,
        company_research_status=cr.research_status if cr else None,
        company_research_result_id=row.company_research_result_id,
        discovered_at=row.discovered_at,
        enriched_at=row.enriched_at,
    )

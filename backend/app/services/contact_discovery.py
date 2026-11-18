from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DEFAULT_TARGET_ROLES, DiscoveryJobStatus
from app.email_enrichment.factory import get_hunter_provider, provider_capabilities
from app.email_enrichment.pipeline import import_results_to_crm
from app.models import Company
from app.models.enrichment import ContactDiscoveryJob, ContactDiscoveryResult
from app.schemas.enrichment import (
    ContactDiscoveryImportRequest,
    ContactDiscoveryJobCreate,
    ContactDiscoveryJobOut,
    ContactDiscoveryResultOut,
    PaginatedContactDiscoveryJobs,
    PaginatedContactDiscoveryResults,
)
from app.tasks.contact_discovery import run_contact_discovery_job_task


def _job_out(job: ContactDiscoveryJob) -> ContactDiscoveryJobOut:
    return ContactDiscoveryJobOut(
        id=job.id,
        name=job.name,
        status=job.status,
        config=json.loads(job.config_json) if job.config_json else {},
        error_message=job.error_message,
        progress_percent=job.progress_percent,
        progress_message=job.progress_message,
        companies_count=job.companies_count,
        results_count=job.results_count,
        celery_task_id=job.celery_task_id,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _result_out(r: ContactDiscoveryResult, company_name: str | None = None) -> ContactDiscoveryResultOut:
    return ContactDiscoveryResultOut(
        id=r.id,
        job_id=r.job_id,
        company_id=r.company_id,
        company_name=company_name,
        first_name=r.first_name,
        last_name=r.last_name,
        job_title=r.job_title,
        normalized_role=r.normalized_role,
        email=r.email,
        linkedin_url=r.linkedin_url,
        discovery_provider=r.discovery_provider,
        discovery_method=r.discovery_method,
        source_url=r.source_url,
        email_status=r.email_status,
        verification_status=r.verification_status,
        verification_score=r.verification_score,
        priority_score=r.priority_score,
        priority_explanation=r.priority_explanation,
        import_status=r.import_status,
        contact_id=r.contact_id,
        discovered_at=r.discovered_at,
        audit_json=r.audit_json,
        person_key=r.person_key,
        is_preferred_email=r.is_preferred_email,
        email_finder_called=r.email_finder_called,
        discovery_outcome=r.discovery_outcome,
        methods_used=r.methods_used,
        alternate_emails_json=r.alternate_emails_json,
        verification_provider=r.verification_provider,
        verified_at=r.verified_at,
    )


async def list_target_roles() -> list[dict[str, str]]:
    return [{"value": r.value, "label": r.value.replace("_", " ").title()} for r in DEFAULT_TARGET_ROLES]


async def list_jobs(session: AsyncSession, page: int = 1, page_size: int = 25) -> PaginatedContactDiscoveryJobs:
    total = (await session.execute(select(func.count(ContactDiscoveryJob.id)))).scalar_one()
    rows = (
        await session.execute(
            select(ContactDiscoveryJob)
            .order_by(ContactDiscoveryJob.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return PaginatedContactDiscoveryJobs(
        items=[_job_out(j) for j in rows], total=total, page=page, page_size=page_size
    )


async def create_job(session: AsyncSession, data: ContactDiscoveryJobCreate) -> ContactDiscoveryJobOut:
    if not data.company_ids:
        raise HTTPException(status_code=400, detail="Select at least one company")
    config = {
        "company_ids": data.company_ids,
        "target_roles": data.target_roles or [r.value for r in DEFAULT_TARGET_ROLES],
        "providers": data.providers or ["hunter"],
        "use_public_website": data.use_public_website,
        "verify_emails": data.verify_emails,
        "use_hunter_domain_search": data.use_hunter_domain_search,
        "force_refresh": data.force_refresh,
    }
    job = ContactDiscoveryJob(
        name=data.name or f"Contact discovery ({len(data.company_ids)} companies)",
        status=DiscoveryJobStatus.PENDING.value,
        config_json=json.dumps(config),
        companies_count=len(data.company_ids),
    )
    session.add(job)
    await session.flush()
    out = _job_out(job)
    if data.auto_start:
        return await start_job(session, job.id)
    return out


async def get_job(session: AsyncSession, job_id: int) -> ContactDiscoveryJobOut:
    job = await session.get(ContactDiscoveryJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Contact discovery job not found")
    return _job_out(job)


async def start_job(session: AsyncSession, job_id: int) -> ContactDiscoveryJobOut:
    job = await session.get(ContactDiscoveryJob, job_id)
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
    await session.commit()
    try:
        task = run_contact_discovery_job_task.delay(job.id)
    except Exception as exc:
        job.status = DiscoveryJobStatus.FAILED.value
        job.error_message = f"Failed to enqueue contact discovery task: {exc}"[:4000]
        job.finished_at = datetime.now(timezone.utc)
        job.progress_message = "Failed to enqueue"
        await session.flush()
        await session.commit()
        raise HTTPException(status_code=503, detail=job.error_message) from exc
    job.celery_task_id = task.id
    await session.flush()
    await session.refresh(job)
    return _job_out(job)


async def list_results(
    session: AsyncSession,
    job_id: int,
    *,
    page: int = 1,
    page_size: int = 50,
    company_id: int | None = None,
    role: str | None = None,
    provider: str | None = None,
    email_status: str | None = None,
    verification_status: str | None = None,
) -> PaginatedContactDiscoveryResults:
    job = await session.get(ContactDiscoveryJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    q = select(ContactDiscoveryResult, Company.name).join(Company, ContactDiscoveryResult.company_id == Company.id)
    q = q.where(ContactDiscoveryResult.job_id == job_id)
    if company_id:
        q = q.where(ContactDiscoveryResult.company_id == company_id)
    if role:
        q = q.where(ContactDiscoveryResult.normalized_role == role)
    if provider:
        q = q.where(ContactDiscoveryResult.discovery_provider == provider)
    if email_status:
        q = q.where(ContactDiscoveryResult.email_status == email_status)
    if verification_status:
        q = q.where(ContactDiscoveryResult.verification_status == verification_status)

    count_q = select(func.count()).select_from(ContactDiscoveryResult).where(ContactDiscoveryResult.job_id == job_id)
    total = (await session.execute(count_q)).scalar_one()
    q = q.order_by(ContactDiscoveryResult.priority_score.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(q)).all()
    return PaginatedContactDiscoveryResults(
        items=[_result_out(r, cn) for r, cn in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


async def import_results(session: AsyncSession, data: ContactDiscoveryImportRequest) -> dict[str, int]:
    from app.database_sync import SessionLocal

    sync = SessionLocal()
    try:
        return import_results_to_crm(sync, data.result_ids)
    finally:
        sync.close()


async def export_results_csv(session: AsyncSession, job_id: int) -> str:
    import csv
    import io

    job = await session.get(ContactDiscoveryJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    rows = (
        await session.execute(
            select(ContactDiscoveryResult, Company.name)
            .join(Company, ContactDiscoveryResult.company_id == Company.id)
            .where(ContactDiscoveryResult.job_id == job_id)
        )
    ).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "first_name",
            "last_name",
            "job_title",
            "role",
            "email",
            "company",
            "provider",
            "method",
            "email_status",
            "verification_status",
            "priority_score",
        ]
    )
    for r, cn in rows:
        w.writerow(
            [
                r.first_name or "",
                r.last_name or "",
                r.job_title or "",
                r.normalized_role or "",
                r.email or "",
                cn or "",
                r.discovery_provider or "",
                r.discovery_method or "",
                r.email_status,
                r.verification_status or "",
                r.priority_score or "",
            ]
        )
    return buf.getvalue()


async def hunter_capabilities(session: AsyncSession) -> dict:
    from app.database_sync import SessionLocal

    sync = SessionLocal()
    try:
        provider = get_hunter_provider(sync)
        caps = provider_capabilities(provider)
        caps["mock"] = getattr(provider, "api_key", None) == "mock"
        return caps
    except Exception as exc:
        return {"error": str(exc), "mock": False}
    finally:
        sync.close()


async def re_enrich_result(session: AsyncSession, result_id: int, force_refresh: bool = True) -> ContactDiscoveryResultOut:
    from app.database_sync import SessionLocal
    from app.email_enrichment.pipeline import re_enrich_result as sync_re_enrich

    sync = SessionLocal()
    try:
        row = sync_re_enrich(sync, result_id, force_refresh=force_refresh)
        if not row:
            raise HTTPException(status_code=404, detail="Result not found or missing name for finder")
        company = await session.get(Company, row.company_id)
        return _result_out(row, company.name if company else None)
    finally:
        sync.close()


async def mark_preferred_email(session: AsyncSession, result_id: int) -> ContactDiscoveryResultOut:
    from app.database_sync import SessionLocal
    from app.email_enrichment.pipeline import set_preferred_email
    from app.models.enrichment import ContactDiscoveryResult

    sync = SessionLocal()
    try:
        set_preferred_email(sync, result_id)
        row = sync.get(ContactDiscoveryResult, result_id)
        if not row:
            raise HTTPException(status_code=404, detail="Result not found")
        company = await session.get(Company, row.company_id)
        return _result_out(row, company.name if company else None)
    finally:
        sync.close()

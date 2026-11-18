from __future__ import annotations

import json

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database_sync import SessionLocal
from app.models.people_search import PeopleSearchJob, PeopleSearchProfile
from app.people_search.orchestrator import UnifiedPeopleSearchService
from app.people_search.planner import plan_criteria_from_description
from app.schemas.people_search import (
    PeopleSearchConfig,
    PeopleSearchJobCreate,
    PeopleSearchProfileCreate,
    PeopleSearchProfileOut,
    PeopleSearchProfileUpdate,
    PeopleSearchRunRequest,
)
from app.services import people_search as people_search_jobs
from app.services.people_search_profile_factory import add_people_search_profile, new_people_search_profile


def _config_from_json(raw: str | None) -> PeopleSearchConfig:
    data = json.loads(raw) if raw else {}
    return PeopleSearchConfig.model_validate(data)


def _profile_out(
    row: PeopleSearchProfile,
    *,
    jobs_count: int = 0,
    last_run: PeopleSearchJob | None = None,
) -> PeopleSearchProfileOut:
    return PeopleSearchProfileOut(
        id=row.id,
        name=row.name,
        description=row.description or "",
        config=_config_from_json(row.config_json),
        created_at=row.created_at,
        updated_at=row.updated_at,
        jobs_count=jobs_count,
        last_run_at=last_run.created_at if last_run else None,
        last_run_status=last_run.status if last_run else None,
        last_run_results_count=last_run.results_count if last_run else None,
    )


async def list_profiles(session: AsyncSession) -> list[PeopleSearchProfileOut]:
    counts = {
        row[0]: row[1]
        for row in (
            await session.execute(
                select(PeopleSearchJob.people_search_profile_id, func.count(PeopleSearchJob.id))
                .where(PeopleSearchJob.people_search_profile_id.isnot(None))
                .group_by(PeopleSearchJob.people_search_profile_id)
            )
        ).all()
    }
    rows = (
        await session.execute(select(PeopleSearchProfile).order_by(PeopleSearchProfile.updated_at.desc()))
    ).scalars().all()
    out: list[PeopleSearchProfileOut] = []
    for row in rows:
        last = (
            await session.execute(
                select(PeopleSearchJob)
                .where(PeopleSearchJob.people_search_profile_id == row.id)
                .order_by(PeopleSearchJob.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        out.append(_profile_out(row, jobs_count=counts.get(row.id, 0), last_run=last))
    return out


async def get_profile(session: AsyncSession, profile_id: int) -> PeopleSearchProfileOut:
    row = await session.get(PeopleSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found")
    count = (
        await session.execute(
            select(func.count(PeopleSearchJob.id)).where(PeopleSearchJob.people_search_profile_id == profile_id)
        )
    ).scalar_one()
    last = (
        await session.execute(
            select(PeopleSearchJob)
            .where(PeopleSearchJob.people_search_profile_id == profile_id)
            .order_by(PeopleSearchJob.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return _profile_out(row, jobs_count=count, last_run=last)


async def create_profile(session: AsyncSession, data: PeopleSearchProfileCreate) -> PeopleSearchProfileOut:
    row = new_people_search_profile(
        name=data.name,
        description=data.description,
        config_json=data.config.model_dump_json(),
    )
    await add_people_search_profile(session, row)
    await session.refresh(row)
    return _profile_out(row, jobs_count=0)


async def update_profile(
    session: AsyncSession, profile_id: int, data: PeopleSearchProfileUpdate
) -> PeopleSearchProfileOut:
    row = await session.get(PeopleSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found")
    if data.name is not None:
        row.name = data.name.strip()
    if data.description is not None:
        row.description = data.description.strip()
    if data.config is not None:
        row.config_json = data.config.model_dump_json()
    await session.flush()
    await session.refresh(row)
    return await get_profile(session, profile_id)


async def delete_profile(session: AsyncSession, profile_id: int) -> None:
    row = await session.get(PeopleSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found")
    await session.delete(row)


async def duplicate_profile(session: AsyncSession, profile_id: int) -> PeopleSearchProfileOut:
    row = await session.get(PeopleSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found")
    copy = new_people_search_profile(
        name=f"{row.name} (copy)"[:128],
        description=row.description or "",
        config_json=row.config_json or "{}",
    )
    await add_people_search_profile(session, copy)
    await session.refresh(copy)
    return _profile_out(copy, jobs_count=0)


def _warnings_for_config(cfg: PeopleSearchConfig) -> tuple[list[str], list[str]]:
    sync = SessionLocal()
    try:
        selected = cfg.providers or ["prospeo"]
        from app.people_search.factory import list_available_people_providers

        available = list_available_people_providers(sync, selected)
        missing = [p for p in selected if p not in {a.provider_id for a in available}]
        criteria = plan_criteria_from_description(
            cfg.query_text,
            target_roles=cfg.target_roles,
            countries=cfg.countries,
            industries=cfg.industries,
            company_domains=cfg.company_domains,
            company_size_min=cfg.company_size_min,
            company_size_max=cfg.company_size_max,
            technologies=cfg.technologies,
            per_page=cfg.max_results_per_provider,
        )
        warnings = UnifiedPeopleSearchService(available).filter_warnings(criteria)
        return warnings, missing
    finally:
        sync.close()


async def run_profile(session: AsyncSession, profile_id: int, data: PeopleSearchRunRequest):
    row = await session.get(PeopleSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found")
    cfg = _config_from_json(row.config_json)
    if not data.confirm_providers:
        raise HTTPException(
            status_code=400,
            detail="Set confirm_providers=true after reviewing selected providers and credit warnings.",
        )
    warnings, missing = _warnings_for_config(cfg)
    payload = PeopleSearchJobCreate(
        name=f"{row.name} — run",
        people_search_profile_id=profile_id,
        query_text=cfg.query_text,
        providers=cfg.providers,
        target_roles=cfg.target_roles,
        countries=cfg.countries,
        industries=cfg.industries,
        company_domains=cfg.company_domains,
        company_size_min=cfg.company_size_min,
        company_size_max=cfg.company_size_max,
        technologies=cfg.technologies,
        max_results_per_provider=cfg.max_results_per_provider,
        max_enrichment_records=cfg.max_enrichment_records,
        verify_emails=cfg.verify_emails,
        auto_start=data.auto_start,
    )
    job_out = await people_search_jobs.create_job(session, payload)
    job_row = await session.get(PeopleSearchJob, job_out.id)
    if job_row:
        job_row.people_search_profile_id = profile_id
        merged = json.loads(job_row.config_json or "{}")
        merged["saved_search_snapshot"] = cfg.model_dump()
        merged["filter_warnings"] = warnings
        merged["providers_unavailable"] = missing
        job_row.config_json = json.dumps(merged)
        await session.flush()
        await session.refresh(job_row)
        return people_search_jobs._job_out(job_row)
    return job_out


async def list_profile_jobs(session: AsyncSession, profile_id: int):
    row = await session.get(PeopleSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found")
    return await people_search_jobs.list_jobs(
        session, page=1, page_size=100, people_search_profile_id=profile_id
    )

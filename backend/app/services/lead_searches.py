from __future__ import annotations

import json

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database_sync import SessionLocal
from app.discovery.query_planner import plan_search_queries
from app.services.lead_search_profile_factory import add_lead_search_profile, new_lead_search_profile
from app.models import DiscoveryJob
from app.models.lead_search import LeadSearchProfile
from app.schemas.lead_search import (
    LeadSearchConfig,
    LeadSearchProfileCreate,
    LeadSearchProfileOut,
    LeadSearchProfileUpdate,
    LeadSearchRunRequest,
    PlanQueriesRequest,
    QueryPlanOut,
)
from app.services import discovery_jobs


def _config_from_json(raw: str | None) -> LeadSearchConfig:
    data = json.loads(raw) if raw else {}
    return LeadSearchConfig.model_validate(data)


def _profile_out(row: LeadSearchProfile, jobs_count: int = 0) -> LeadSearchProfileOut:
    return LeadSearchProfileOut(
        id=row.id,
        name=row.name,
        description=row.description or "",
        config=_config_from_json(row.config_json),
        created_at=row.created_at,
        updated_at=row.updated_at,
        jobs_count=jobs_count,
    )


async def list_profiles(session: AsyncSession) -> list[LeadSearchProfileOut]:
    count_rows = (
        await session.execute(
            select(DiscoveryJob.lead_search_profile_id, func.count(DiscoveryJob.id))
            .where(DiscoveryJob.lead_search_profile_id.isnot(None))
            .group_by(DiscoveryJob.lead_search_profile_id)
        )
    ).all()
    counts = {row[0]: row[1] for row in count_rows}
    rows = (
        await session.execute(select(LeadSearchProfile).order_by(LeadSearchProfile.updated_at.desc()))
    ).scalars().all()
    return [_profile_out(r, counts.get(r.id, 0)) for r in rows]


async def get_profile(session: AsyncSession, profile_id: int) -> LeadSearchProfileOut:
    row = await session.get(LeadSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Search profile not found")
    count = (
        await session.execute(
            select(func.count(DiscoveryJob.id)).where(DiscoveryJob.lead_search_profile_id == profile_id)
        )
    ).scalar_one()
    return _profile_out(row, count)


async def create_profile(session: AsyncSession, data: LeadSearchProfileCreate) -> LeadSearchProfileOut:
    row = new_lead_search_profile(
        name=data.name,
        description=data.description,
        config_json=data.config.model_dump_json(),
    )
    await add_lead_search_profile(session, row)
    return _profile_out(row, 0)


async def update_profile(
    session: AsyncSession, profile_id: int, data: LeadSearchProfileUpdate
) -> LeadSearchProfileOut:
    row = await session.get(LeadSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Search profile not found")
    if data.name is not None:
        row.name = data.name.strip()
    if data.description is not None:
        row.description = data.description.strip()
    if data.config is not None:
        row.config_json = data.config.model_dump_json()
    await session.flush()
    count = (
        await session.execute(
            select(func.count(DiscoveryJob.id)).where(DiscoveryJob.lead_search_profile_id == profile_id)
        )
    ).scalar_one()
    await session.refresh(row)
    return _profile_out(row, count)


async def delete_profile(session: AsyncSession, profile_id: int) -> None:
    row = await session.get(LeadSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Search profile not found")
    await session.delete(row)


async def duplicate_profile(session: AsyncSession, profile_id: int) -> LeadSearchProfileOut:
    row = await session.get(LeadSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Search profile not found")
    copy = new_lead_search_profile(
        name=f"{row.name} (copy)"[:128],
        description=row.description or "",
        config_json=row.config_json or "{}",
    )
    await add_lead_search_profile(session, copy)
    return _profile_out(copy, 0)


def plan_queries_for_profile(row: LeadSearchProfile) -> QueryPlanOut:
    cfg = _config_from_json(row.config_json)
    sync = SessionLocal()
    try:
        plan = plan_search_queries(
            sync,
            description=row.description,
            country_ids=cfg.target_countries,
            industry=cfg.industry,
            keyword_override=cfg.search_query or None,
            allow_ai=True,
        )
    finally:
        sync.close()
    return QueryPlanOut(**plan.to_dict())


def plan_queries_preview(data: PlanQueriesRequest) -> QueryPlanOut:
    sync = SessionLocal()
    try:
        plan = plan_search_queries(
            sync,
            description=data.description,
            country_ids=data.config.target_countries,
            industry=data.config.industry,
            keyword_override=data.config.search_query or None,
            allow_ai=True,
        )
    finally:
        sync.close()
    return QueryPlanOut(**plan.to_dict())


async def run_profile(session: AsyncSession, profile_id: int, *, auto_start: bool = True):
    row = await session.get(LeadSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Search profile not found")
    cfg = _config_from_json(row.config_json)
    sync = SessionLocal()
    try:
        plan = plan_search_queries(
            sync,
            description=row.description,
            country_ids=cfg.target_countries,
            industry=cfg.industry,
            keyword_override=cfg.search_query or None,
            allow_ai=True,
        )
    finally:
        sync.close()

    from app.schemas.discovery import DiscoveryJobCreate

    job_payload = DiscoveryJobCreate(
        name=f"{row.name} — {row.updated_at.strftime('%Y-%m-%d %H:%M') if row.updated_at else 'run'}",
        search_query=cfg.search_query or row.description[:200],
        target_countries=cfg.target_countries,
        source_types=cfg.source_types if cfg.source_types else [],
        max_agencies=cfg.max_agencies,
        max_pages=cfg.max_pages,
        industry=cfg.industry,
        min_case_study_age_days=cfg.min_case_study_age_days,
        seed_urls=cfg.seed_urls,
        auto_start=False,
    )
    job = await discovery_jobs.create_job(session, job_payload)
    job_row = await session.get(DiscoveryJob, job.id)
    if not job_row:
        raise HTTPException(status_code=500, detail="Failed to create discovery job")
    merged_config = json.loads(job_row.config_json or "{}")
    merged_config.update(
        {
            "description": row.description,
            "seed_mode": cfg.seed_mode,
            "generated_queries": [q.to_dict() for q in plan.queries],
            "query_plan": plan.to_dict(),
            "exclusions": plan.exclusions,
        }
    )
    job_row.config_json = json.dumps(merged_config)
    job_row.lead_search_profile_id = profile_id
    await session.flush()
    if auto_start:
        return await discovery_jobs.start_job(session, job.id)
    return await discovery_jobs.get_job(session, job.id)


async def list_profile_jobs(session: AsyncSession, profile_id: int):
    row = await session.get(LeadSearchProfile, profile_id)
    if not row:
        raise HTTPException(status_code=404, detail="Search profile not found")
    return await discovery_jobs.list_jobs_for_profile(session, profile_id)

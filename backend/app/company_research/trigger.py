from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.company_research.icp import icp_from_config
from app.core.enums import DiscoveryJobStatus
from app.models.company_research import PeopleSearchCompanyResearchJob
from app.models.people_search import PeopleSearchJob


def _effective_job_config(raw: dict) -> dict:
    snap = raw.get("saved_search_snapshot")
    if isinstance(snap, dict):
        merged = dict(snap)
        merged.update(raw)
        return merged
    return raw


def research_config_from_people_job(ps_job: PeopleSearchJob) -> dict:
    cfg = _effective_job_config(json.loads(ps_job.config_json or "{}"))
    out = {
        "auto_company_research": bool(cfg.get("auto_company_research")),
        "icp_profile_id": cfg.get("icp_profile_id"),
        "icp_overrides": cfg.get("icp_overrides") or {},
        "target_industries": cfg.get("target_industries") or [],
        "excluded_company_types": cfg.get("excluded_company_types") or [],
        "geography_restrictions": cfg.get("geography_restrictions") or [],
        "target_company_size": cfg.get("target_company_size"),
        "min_fit_score": cfg.get("min_fit_score"),
    }
    out["icp"] = icp_from_config(out)
    return out


def should_auto_start_company_research(ps_job: PeopleSearchJob) -> bool:
    cfg = _effective_job_config(json.loads(ps_job.config_json or "{}"))
    return bool(cfg.get("auto_company_research"))


def enqueue_company_research(session: Session, people_search_job_id: int, *, force: bool = False) -> int | None:
    ps_job = session.get(PeopleSearchJob, people_search_job_id)
    if not ps_job or ps_job.status != DiscoveryJobStatus.COMPLETED.value:
        return None
    existing = session.execute(
        select(PeopleSearchCompanyResearchJob)
        .where(PeopleSearchCompanyResearchJob.people_search_job_id == people_search_job_id)
        .order_by(PeopleSearchCompanyResearchJob.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if existing and existing.status in (
        DiscoveryJobStatus.RUNNING.value,
        DiscoveryJobStatus.QUEUED.value,
        DiscoveryJobStatus.PENDING.value,
    ):
        return existing.id
    if existing and existing.status == DiscoveryJobStatus.COMPLETED.value and not force:
        return existing.id

    cfg = research_config_from_people_job(ps_job)
    row = PeopleSearchCompanyResearchJob(
        people_search_job_id=people_search_job_id,
        status=DiscoveryJobStatus.QUEUED.value,
        config_json=json.dumps(cfg),
    )
    session.add(row)
    session.flush()
    session.commit()

    from app.tasks.company_research import run_company_research_job_task

    task = run_company_research_job_task.delay(row.id)
    row.celery_task_id = task.id
    session.commit()
    return row.id

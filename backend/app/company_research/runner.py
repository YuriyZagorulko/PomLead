from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.company_research.fetch_public import fetch_public_company_info
from app.company_research.grouping import group_people_results
from app.company_research.icp import icp_from_config
from app.company_research.progress import (
    STAGE_ANALYZING,
    STAGE_COLLECTING,
    STAGE_COMPLETED,
    STAGE_FAILED,
    STAGE_FETCHING,
    STAGE_ICP,
    STAGE_RESOLVING,
    STAGE_SAVING,
)
from app.company_research.qualify import qualify_company_with_ai
from app.company_research.resolve import resolve_official_website
from app.core.enums import DiscoveryJobStatus
from app.discovery.crawl.fetcher import HttpFetcher
from app.models.company_research import PeopleSearchCompanyResearchJob, PeopleSearchCompanyResearchResult
from app.models.people_search import PeopleSearchJob, PeopleSearchResult


def _update_progress(
    session: Session,
    job: PeopleSearchCompanyResearchJob,
    cfg: dict[str, Any],
    *,
    stage: str,
    current_company: str | None = None,
) -> None:
    prog = cfg.setdefault("progress", {})
    prog["current_stage"] = stage
    prog["last_updated_at"] = datetime.now(timezone.utc).isoformat()
    if current_company is not None:
        prog["current_company"] = current_company
    job.config_json = json.dumps(cfg)
    session.commit()


def run_company_research_job(session: Session, research_job_id: int) -> None:
    job = session.get(PeopleSearchCompanyResearchJob, research_job_id)
    if not job:
        return
    ps_job = session.get(PeopleSearchJob, job.people_search_job_id)
    if not ps_job:
        job.status = DiscoveryJobStatus.FAILED.value
        job.error_message = "People search job not found"
        session.commit()
        return

    cfg = json.loads(job.config_json or "{}")
    icp = icp_from_config(cfg)
    cfg["icp"] = icp
    job.status = DiscoveryJobStatus.RUNNING.value
    job.started_at = datetime.now(timezone.utc)
    job.error_message = None
    _update_progress(session, job, cfg, stage=STAGE_COLLECTING)

    people_rows = (
        session.execute(select(PeopleSearchResult).where(PeopleSearchResult.job_id == ps_job.id))
        .scalars()
        .all()
    )
    groups = group_people_results(people_rows)
    job.total_companies = len(groups)
    cfg["stats"] = {
        "total_companies": len(groups),
        "processed_companies": 0,
        "successful": 0,
        "failed": 0,
        "needs_review": 0,
        "strong_fit": 0,
        "potential_fit": 0,
    }
    job.config_json = json.dumps(cfg)
    session.commit()

    fetcher = HttpFetcher(timeout=15.0, min_delay_seconds=0.4)
    try:
        for grouped in groups:
            cfg = json.loads(job.config_json or "{}")
            stats = cfg.setdefault("stats", {})
            name = grouped.original_name or grouped.company_domain or grouped.company_key
            _update_progress(session, job, cfg, stage=STAGE_RESOLVING, current_company=name)

            result_row = PeopleSearchCompanyResearchResult(
                research_job_id=job.id,
                company_key=grouped.company_key,
                original_name=grouped.original_name,
                normalized_name=grouped.normalized_name or None,
                country=grouped.country,
                linkedin_reference_url=grouped.linkedin_reference_url,
                research_status="researching",
            )
            session.add(result_row)
            session.flush()

            resolution = resolve_official_website(
                session,
                fetcher,
                company_name=grouped.original_name,
                prospeo_domain=grouped.company_domain,
                country=grouped.country,
            )
            result_row.resolved_domain = resolution.resolved_domain
            result_row.website_url = resolution.website_url
            result_row.resolution_method = resolution.method
            result_row.resolution_confidence = resolution.confidence

            fetch_summary = None
            if resolution.website_url and not resolution.needs_review:
                _update_progress(session, job, cfg, stage=STAGE_FETCHING, current_company=name)
                fetch_summary = fetch_public_company_info(fetcher, resolution.website_url)
            elif resolution.website_url:
                fetch_summary = fetch_public_company_info(fetcher, resolution.website_url)
            else:
                from app.company_research.schemas import FetchSummary

                fetch_summary = FetchSummary(errors=[resolution.evidence])

            result_row.fetch_summary_json = json.dumps(fetch_summary.model_dump())

            _update_progress(session, job, cfg, stage=STAGE_ANALYZING, current_company=name)
            qualification, ai_error = qualify_company_with_ai(
                session,
                company_name=grouped.original_name,
                domain=resolution.resolved_domain,
                country=grouped.country,
                fetch_summary=fetch_summary,
                resolution_evidence=resolution.evidence,
                icp=icp,
                needs_review=resolution.needs_review,
            )

            _update_progress(session, job, cfg, stage=STAGE_ICP, current_company=name)
            if qualification:
                result_row.company_fit_score = qualification.company_fit_score
                result_row.qualification = qualification.qualification
                result_row.qualification_json = qualification.model_dump_json()
                result_row.evidence_json = json.dumps([e.model_dump() for e in qualification.evidence])
                result_row.research_status = "completed" if not resolution.needs_review else "needs_review"
                stats["successful"] = int(stats.get("successful", 0)) + 1
                q = qualification.qualification
                if q == "needs_review" or result_row.research_status == "needs_review":
                    stats["needs_review"] = int(stats.get("needs_review", 0)) + 1
                if q == "strong_fit":
                    stats["strong_fit"] = int(stats.get("strong_fit", 0)) + 1
                if q == "potential_fit":
                    stats["potential_fit"] = int(stats.get("potential_fit", 0)) + 1
            else:
                result_row.research_status = "failed"
                result_row.error_message = ai_error or "Qualification failed"
                result_row.qualification_json = json.dumps({"qualification_pending": True, "error": ai_error})
                stats["failed"] = int(stats.get("failed", 0)) + 1

            result_row.researched_at = datetime.now(timezone.utc)
            _update_progress(session, job, cfg, stage=STAGE_SAVING, current_company=name)

            for pid in grouped.person_result_ids:
                person = session.get(PeopleSearchResult, pid)
                if person:
                    person.company_research_key = grouped.company_key
                    person.company_research_result_id = result_row.id

            stats["processed_companies"] = int(stats.get("processed_companies", 0)) + 1
            job.processed_companies = stats["processed_companies"]
            cfg["stats"] = stats
            job.config_json = json.dumps(cfg)
            session.commit()

        job.status = DiscoveryJobStatus.COMPLETED.value
        job.finished_at = datetime.now(timezone.utc)
        cfg = json.loads(job.config_json or "{}")
        _update_progress(session, job, cfg, stage=STAGE_COMPLETED, current_company=None)
    except Exception as exc:
        job.status = DiscoveryJobStatus.FAILED.value
        job.error_message = str(exc)[:4000]
        job.finished_at = datetime.now(timezone.utc)
        cfg = json.loads(job.config_json or "{}")
        _update_progress(session, job, cfg, stage=STAGE_FAILED)
    finally:
        fetcher.close()

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.enums import DiscoveryJobStatus
from sqlalchemy import select

from app.models.people_search import PeopleSearchJob, PeopleSearchResult
from app.people_search.enrichment import enrich_people_confirmed
from app.people_search.factory import list_available_people_providers
from app.people_search.orchestrator import UnifiedPeopleSearchService
from app.people_search.planner import plan_criteria_from_description
from app.people_search.progress import (
    STAGE_COMPLETED,
    STAGE_DEDUPLICATING,
    STAGE_FAILED,
    STAGE_INITIALIZING,
    STAGE_NORMALIZING,
    STAGE_PLANNING,
    STAGE_SAVING,
    STAGE_SEARCHING,
    set_job_progress,
)
from app.people_search.types import UnifiedPersonCandidate
from app.email_enrichment.roles import normalize_role
from app.company_research.trigger import enqueue_company_research, should_auto_start_company_research


def run_people_search_job(session: Session, job_id: int) -> None:
    job = session.get(PeopleSearchJob, job_id)
    if not job:
        return
    cfg = json.loads(job.config_json) if job.config_json else {}
    job.status = DiscoveryJobStatus.RUNNING.value
    job.started_at = datetime.now(timezone.utc)
    job.progress_percent = 0
    set_job_progress(session, job, cfg, stage=STAGE_INITIALIZING, message="Initializing search job")

    set_job_progress(session, job, cfg, stage=STAGE_PLANNING, message="Planning search criteria")
    criteria = plan_criteria_from_description(
        cfg.get("query_text") or "",
        target_roles=cfg.get("target_roles"),
        countries=cfg.get("countries"),
        industries=cfg.get("industries"),
        company_domains=cfg.get("company_domains"),
        company_size_min=cfg.get("company_size_min"),
        company_size_max=cfg.get("company_size_max"),
        technologies=cfg.get("technologies"),
        per_page=int(cfg.get("max_results_per_provider") or 25),
    )
    cfg["planned_criteria"] = criteria.__dict__
    job.config_json = json.dumps(cfg)

    provider_ids = cfg.get("providers") or ["prospeo", "hunter"]
    providers = list_available_people_providers(session, provider_ids)
    if not providers:
        job.status = DiscoveryJobStatus.FAILED.value
        job.error_message = "No enabled people providers with credentials."
        job.finished_at = datetime.now(timezone.utc)
        set_job_progress(session, job, cfg, stage=STAGE_FAILED, message="No providers available")
        return

    service = UnifiedPeopleSearchService(providers)
    cfg["filter_warnings"] = service.filter_warnings(criteria)
    job.config_json = json.dumps(cfg)
    session.commit()

    provider_statuses: dict[str, str] = {p.provider_id: "pending" for p in providers}

    def progress(provider: str, state: str) -> None:
        if state == "searching":
            provider_statuses[provider] = "searching"
            set_job_progress(
                session,
                job,
                cfg,
                stage=STAGE_SEARCHING,
                message=f"Searching with {provider}",
                provider_statuses=dict(provider_statuses),
            )
        else:
            provider_statuses[provider] = state
            set_job_progress(
                session,
                job,
                cfg,
                stage=STAGE_SEARCHING,
                message=f"{provider}: {state}",
                provider_statuses=dict(provider_statuses),
            )

    set_job_progress(
        session,
        job,
        cfg,
        stage=STAGE_SEARCHING,
        message="Searching providers",
        provider_statuses=dict(provider_statuses),
    )

    merged, slices = service.search(criteria, progress_callback=progress)
    provider_errors = {
        s.provider: s.message for s in slices if not s.ok and not s.skipped
    }
    provider_skipped = {s.provider: s.message for s in slices if s.skipped}
    cfg["provider_slices"] = [
        {
            "provider": s.provider,
            "ok": s.ok,
            "skipped": s.skipped,
            "count": len(s.people),
            "error_code": s.error_code,
            "message": s.message,
            "credits_used": s.credits_used,
            "credits_estimated": s.credits_estimated,
            "requests_count": s.requests_count,
        }
        for s in slices
    ]
    cfg["provider_errors"] = provider_errors
    cfg["provider_skipped"] = provider_skipped
    processed = sum(int(s.requests_count or 0) for s in slices)
    set_job_progress(
        session,
        job,
        cfg,
        stage=STAGE_NORMALIZING,
        message="Normalizing provider results",
        processed_count=processed,
        provider_statuses=dict(provider_statuses),
    )

    set_job_progress(session, job, cfg, stage=STAGE_DEDUPLICATING, message="Deduplicating people")

    set_job_progress(session, job, cfg, stage=STAGE_SAVING, message="Saving results", found_count=len(merged))
    for person in merged:
        session.add(_result_from_person(job.id, person))

    job.results_count = len(merged)
    job.progress_percent = 100
    job.status = DiscoveryJobStatus.COMPLETED.value
    job.finished_at = datetime.now(timezone.utc)
    set_job_progress(
        session,
        job,
        cfg,
        stage=STAGE_COMPLETED,
        message=f"Found {len(merged)} unique people",
        found_count=len(merged),
        processed_count=processed,
        provider_statuses=dict(provider_statuses),
    )
    if should_auto_start_company_research(job):
        enqueue_company_research(session, job.id, force=False)


def run_people_search_enrichment(session: Session, job_id: int, result_ids: list[int], *, user_confirmed: bool) -> dict:
    if not user_confirmed:
        raise ValueError("Enrichment requires explicit user confirmation")
    job = session.get(PeopleSearchJob, job_id)
    if not job:
        raise ValueError("Job not found")
    cfg = json.loads(job.config_json) if job.config_json else {}
    rows = (
        session.execute(
            select(PeopleSearchResult).where(
                PeopleSearchResult.job_id == job_id,
                PeopleSearchResult.id.in_(result_ids),
            )
        )
        .scalars()
        .all()
    )
    people = [_person_from_row(r) for r in rows]
    to_enrich: list[UnifiedPersonCandidate] = []
    skipped_already = 0
    for row, person in zip(rows, people, strict=True):
        if row.enrichment_status == "enriched" and row.email and not cfg.get("force_re_enrich"):
            skipped_already += 1
            continue
        to_enrich.append(person)
    providers = list_available_people_providers(session, cfg.get("providers") or [])
    provider_ids = cfg.get("providers") or [p.provider_id for p in providers]
    max_records = int(cfg.get("max_enrichment_records") or 25)
    updated, credits, errors = enrich_people_confirmed(
        to_enrich,
        providers,
        provider_ids=provider_ids,
        verify_emails=bool(cfg.get("verify_emails", True)),
        max_records=max_records,
    )
    by_key = {p.person_key: p for p in updated}
    for row in rows:
        person = by_key.get(row.person_key)
        if not person:
            continue
        row.email = person.email
        row.email_status = person.email_status
        row.email_verification_status = person.email_verification_status
        row.enrichment_status = person.enrichment_status
        row.enriched_at = datetime.now(timezone.utc)
    cfg["last_enrichment_credits"] = credits
    cfg["last_enrichment_errors"] = errors
    cfg["last_enrichment_skipped_already_enriched"] = skipped_already
    job.config_json = json.dumps(cfg)
    session.commit()
    return {"credits_used": credits, "errors": errors, "enriched": len(updated)}


def _result_from_person(job_id: int, person: UnifiedPersonCandidate) -> PeopleSearchResult:
    return PeopleSearchResult(
        job_id=job_id,
        person_key=person.person_key,
        first_name=person.first_name,
        last_name=person.last_name,
        full_name=person.full_name,
        job_title=person.job_title,
        normalized_role=normalize_role(person.job_title or "").value if person.job_title else None,
        company_name=person.company_name,
        company_domain=person.company_domain,
        country=person.country,
        linkedin_url=person.linkedin_url,
        email=person.email,
        email_status=person.email_status or "not_found",
        email_verification_status=person.email_verification_status,
        primary_provider=person.providers[0] if person.providers else None,
        providers_json=json.dumps(person.providers),
        provider_attribution_json=json.dumps(person.provider_records),
        lead_score=person.lead_score,
        lead_score_explanation=person.lead_score_explanation,
        enrichment_status=person.enrichment_status,
        import_status="pending",
    )


def _person_from_row(row: PeopleSearchResult) -> UnifiedPersonCandidate:
    providers = json.loads(row.providers_json) if row.providers_json else []
    records = json.loads(row.provider_attribution_json) if row.provider_attribution_json else []
    return UnifiedPersonCandidate(
        person_key=row.person_key,
        first_name=row.first_name,
        last_name=row.last_name,
        full_name=row.full_name,
        job_title=row.job_title,
        company_name=row.company_name,
        company_domain=row.company_domain,
        country=row.country,
        linkedin_url=row.linkedin_url,
        email=row.email,
        email_status=row.email_status,
        email_verification_status=row.email_verification_status,
        providers=providers,
        provider_records=records,
        lead_score=row.lead_score,
        lead_score_explanation=row.lead_score_explanation,
        enrichment_status=row.enrichment_status or "search_only",
    )

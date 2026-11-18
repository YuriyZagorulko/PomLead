from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.domain import normalize_domain
from app.core.enums import DiscoveryJobStatus, DiscoverySourceType
from app.discovery.crawl.fetcher import HttpFetcher
from app.discovery.persistence import persist_finding
from app.discovery.query_planner import plan_search_queries, planned_queries_from_dicts
from app.discovery.registry import get_source
from app.discovery.sources.agency_seed_fallback import fallback_agency_portfolio_urls
from app.discovery.search.agency_discovery import AgencyUrlDiscoveryResult, discover_agency_urls
from app.discovery.search.factory import get_web_search_provider
from app.discovery.types import JobConfig, normalize_seed_mode
from app.models import DiscoveryJob
from app.models.discovery import DiscoveryJobResult


def resolve_search_urls(config: JobConfig, session: Session, log) -> AgencyUrlDiscoveryResult:
    empty = AgencyUrlDiscoveryResult()
    if normalize_seed_mode(config.seed_mode) == "manual_only":
        log("Seed mode: manual URLs only (public web search skipped).")
        return empty

    provider = get_web_search_provider(session)

    if config.generated_queries:
        planned = planned_queries_from_dicts(config.generated_queries)
        exclusions = list(config.exclusions or [])
        planner_label = "saved queries"
    else:
        plan = plan_search_queries(
            session,
            description=config.description or config.search_query,
            country_ids=config.target_countries,
            industry=config.industry,
            keyword_override=config.search_query or None,
            allow_ai=True,
        )
        planned = plan.queries
        exclusions = plan.exclusions
        planner_label = plan.planner

    if not planned:
        log("No search queries planned; check description and target countries.")
        return empty

    log(f"Query planner: {planner_label}, {len(planned)} web search queries scheduled")

    result = discover_agency_urls(
        provider,
        planned,
        max_agencies=config.max_agencies,
        exclusions=exclusions,
    )
    for err in result.errors:
        log(f"Public web search warning: {err}")
    log(
        f"Web search: {result.brave_queries_executed} queries, "
        f"{result.unique_domains} unique agency domains, {len(result.urls)} URLs to crawl"
    )
    if not result.urls and not result.errors:
        log("Public web search returned no agency URLs for the planned queries.")
    if not result.urls:
        fallback = fallback_agency_portfolio_urls(
            config.description or config.search_query or "",
            max_urls=config.max_agencies,
        )
        if fallback:
            log(f"Using {len(fallback)} public agency portfolio URL(s) (web search fallback).")
            result.urls.extend(fallback)
            result.unique_domains = len({normalize_domain(u) for u in result.urls if normalize_domain(u)})
    return result


def run_agency_crawl_pipeline(session: Session, job_id: int, *, cancel_flag: dict) -> bool:
    """Agency URL search + case study crawl. Returns True if crawl ran."""
    job = session.get(DiscoveryJob, job_id)
    if not job:
        return False

    config_data = json.loads(job.config_json) if job.config_json else {}
    config = JobConfig.from_dict(
        {**config_data, "search_query": job.search_query or config_data.get("search_query", "")}
    )
    if not config.source_types:
        config.source_types = [
            DiscoverySourceType.AGENCY_CASE_STUDY.value,
            DiscoverySourceType.SEARCH_ENGINE.value,
        ]

    if job.status != DiscoveryJobStatus.RUNNING.value:
        job.status = DiscoveryJobStatus.RUNNING.value
        job.started_at = datetime.now(timezone.utc)
        job.progress_percent = max(job.progress_percent, 10)
        job.error_message = None
        session.commit()

    def log(msg: str) -> None:
        job.progress_message = msg[:2000]
        session.commit()

    def cancel_check() -> bool:
        session.refresh(job)
        return job.status == DiscoveryJobStatus.CANCELLED.value or cancel_flag.get("cancelled", False)

    http_fetcher = HttpFetcher(min_delay_seconds=0.2)

    log("Generating search queries from your description…")
    discovery = resolve_search_urls(config, session, log)
    job.brave_queries_executed = discovery.brave_queries_executed
    job.brave_unique_domains = discovery.unique_domains
    session.commit()

    search_urls = discovery.urls
    merged_seeds = list(dict.fromkeys(list(config.seed_urls) + search_urls))
    if not merged_seeds:
        log(
            "Agency crawl skipped: no agency URLs (public web search blocked or no manual seeds)."
        )
        session.commit()
        http_fetcher.close()
        return False

    crawl_config = JobConfig(**{**config.to_dict(), "seed_urls": merged_seeds})
    log(f"Crawling {len(merged_seeds)} agency site(s) for case studies and client companies…")
    sources = [get_source(st) for st in config.source_types if st != DiscoverySourceType.SEARCH_ENGINE.value]
    sources = [s for s in sources if s is not None]
    if not sources:
        sources = [get_source(DiscoverySourceType.AGENCY_CASE_STUDY.value)]

    total_steps = max(len(sources), 1)
    findings_count = 0
    persisted_keys: set[tuple[str, str]] = set()

    from app.discovery.base import SourceContext

    ctx = SourceContext(fetcher=http_fetcher, cancel_check=cancel_check, log=log)

    try:
        for idx, source in enumerate(sources):
            if cancel_check():
                job.status = DiscoveryJobStatus.CANCELLED.value
                break
            if source is None:
                continue
            log(f"Running source: {source.label}")
            findings = source.discover(crawl_config, ctx)
            for finding in findings:
                if cancel_check():
                    break
                dedupe_key = (
                    (finding.customer_name or "").strip().lower(),
                    (finding.case_study_url or "").strip().lower(),
                )
                if dedupe_key in persisted_keys:
                    continue
                persisted_keys.add(dedupe_key)
                persist_finding(session, job, finding)
                findings_count += 1
            job.progress_percent = int(((idx + 1) / total_steps) * 90)
            session.commit()

        if job.status == DiscoveryJobStatus.RUNNING.value:
            job.progress_percent = 90
            job.progress_message = f"Agency crawl done. {findings_count} customer findings."
    except Exception as exc:
        job.error_message = str(exc)[:4000]
        job.progress_message = "Agency crawl failed"
    finally:
        _refresh_job_counts(session, job)
        session.commit()
        http_fetcher.close()
    return True


def run_discovery_pipeline(session: Session, job_id: int, *, cancel_flag: dict) -> None:
    from app.discovery.agent.orchestrator import run_agent_discovery

    run_agent_discovery(session, job_id, cancel_flag=cancel_flag)


def _refresh_job_counts(session: Session, job: DiscoveryJob) -> None:
    all_results = session.scalar(
        select(func.count(DiscoveryJobResult.id)).where(DiscoveryJobResult.job_id == job.id)
    ) or 0
    qualified = (
        session.scalar(
            select(func.count(func.distinct(DiscoveryJobResult.customer_name))).where(
                DiscoveryJobResult.job_id == job.id,
                DiscoveryJobResult.qualification_status == "confirmed",
                DiscoveryJobResult.relationship_confirmed.is_(True),
            )
        )
        or 0
    )
    job.raw_candidates_found = all_results
    job.qualified_customers_found = qualified
    job.customers_found = qualified
    job.agencies_found = (
        session.scalar(
            select(func.count(func.distinct(DiscoveryJobResult.agency_id))).where(
                DiscoveryJobResult.job_id == job.id
            )
        )
        or 0
    )
    job.case_studies_found = (
        session.scalar(
            select(func.count(func.distinct(DiscoveryJobResult.case_study_id))).where(
                DiscoveryJobResult.job_id == job.id
            )
        )
        or 0
    )
    job.companies_found = (
        session.scalar(
            select(func.count(DiscoveryJobResult.id)).where(
                DiscoveryJobResult.job_id == job.id,
                DiscoveryJobResult.existing_company_id.isnot(None),
            )
        )
        or 0
    )

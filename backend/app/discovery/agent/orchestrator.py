from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import DiscoveryJobStatus
from app.core.search_countries import SEARCH_COUNTRY_BY_ID
from app.discovery.agent.strategy_planner import plan_agent_strategy
from app.discovery.crawl.fetcher import HttpFetcher
from app.discovery.leads.persist import upsert_lead_company, upsert_lead_contact
from app.discovery.extraction.client_qualification import _is_noise_customer_name
from app.discovery.pipeline import run_agency_crawl_pipeline
from app.discovery.sources.github_api import github_search_organizations
from app.discovery.sources.wikipedia_api import wikipedia_company_website, wikipedia_search_companies
from app.discovery.types import JobConfig, normalize_seed_mode
from app.email_enrichment.public_website import discover_public_contacts
from app.email_enrichment.roles import normalize_role
from app.models import Company, DiscoveryJob
from app.models.discovery import DiscoveryJobResult


WIKI_SKIP_TITLES = re.compile(
    r"\b(list of|rebellion|tower|payment rail|shop pay)\b",
    re.I,
)

AGENCY_LIKE = re.compile(
    r"\b(agency|agencies|studio|consultancy|consulting firm|systems integrator|dev shop|software house)\b",
    re.I,
)


def _is_likely_agency(name: str, snippet: str) -> bool:
    blob = f"{name} {snippet}"
    return bool(AGENCY_LIKE.search(blob))


def _score_relevance(strategy_type: str, name: str, snippet: str) -> tuple[int, str]:
    blob = f"{name} {snippet}".lower()
    score = 40
    reasons: list[str] = []
    for kw, pts in (
        ("saas", 15),
        ("software", 12),
        ("ai", 10),
        ("cloud", 8),
        ("platform", 8),
        ("fintech", 8),
        ("startup", 10),
    ):
        if kw in blob:
            score += pts
            reasons.append(kw)
    if "(company)" in name.lower() or name.endswith(", Inc."):
        score += 15
        reasons.append("company article")
    if strategy_type == "agency_case_studies" and _is_likely_agency(name, snippet):
        score -= 30
        reasons.append("looks like agency not end customer")
    score = max(0, min(100, score))
    return score, f"Signals: {', '.join(reasons) or 'general B2B mention'}"


def _country_label(country_ids: list[str]) -> str | None:
    if not country_ids:
        return None
    opt = SEARCH_COUNTRY_BY_ID.get(country_ids[0])
    return opt.label if opt else country_ids[0]


def _enrich_company_people(
    session: Session,
    company: Company,
    fetcher: HttpFetcher,
    target_roles: list[str],
    job_id: int,
    profile_id: int | None,
) -> int:
    if not company.website:
        return 0
    people = discover_public_contacts(company.website, fetcher, target_roles)
    count = 0
    for p in people:
        upsert_lead_contact(
            session,
            company=company,
            first_name=p.first_name,
            last_name=p.last_name,
            job_title=p.job_title,
            email=p.email,
            linkedin_url=p.linkedin_url,
            phone=None,
            normalized_role=normalize_role(p.job_title).value,
            discovery_method=p.discovery_method or "public_website",
            source_url=p.source_url,
            email_status=p.email_status,
            discovery_job_id=job_id,
            lead_search_profile_id=profile_id,
        )
        count += 1
    return count


def _sync_discovery_results_to_leads(session: Session, job: DiscoveryJob) -> tuple[int, int]:
    rows = session.execute(select(DiscoveryJobResult).where(DiscoveryJobResult.job_id == job.id)).scalars().all()
    created = 0
    updated = 0
    for r in rows:
        if r.qualification_status != "confirmed" or not r.relationship_confirmed:
            continue
        if r.evidence_type not in (
            "case_study_title",
            "labeled_client",
            "client_logo_caption",
            "url_slug_body_match",
        ):
            continue
        if not r.customer_name or _is_noise_customer_name(r.customer_name):
            continue
        if "?" in r.customer_name:
            continue
        score, expl = _score_relevance(
            "agency_case_studies",
            r.customer_name,
            r.evidence_text or r.source_excerpt or "",
        )
        if score < 25:
            continue
        expl = f"{expl} Evidence: {r.evidence_type or 'unknown'} — {(r.evidence_text or '')[:200]}"
        _, is_new = upsert_lead_company(
            session,
            name=r.customer_name,
            website=r.customer_website or (f"https://{r.customer_domain}" if r.customer_domain else None),
            country=None,
            description=r.project_description,
            relevance_score=score,
            qualification_explanation=expl,
            possible_software_needs="Identified via agency case study with explicit client evidence",
            outreach_readiness="partial" if r.customer_website or r.customer_domain else "not_ready",
            source_type="agency_case_study_client",
            source_url=r.case_study_url,
            snippet=r.evidence_text or r.source_excerpt,
            discovery_job_id=job.id,
            lead_search_profile_id=job.lead_search_profile_id,
            confidence=r.extraction_confidence or "medium",
        )
        if is_new:
            created += 1
        else:
            updated += 1
    return created, updated


def _enrich_confirmed_case_study_leads(
    session: Session,
    job: DiscoveryJob,
    fetcher: HttpFetcher,
    target_roles: list[str],
) -> int:
    from app.lead_enrichment.orchestrator import enrich_lead_company

    count = 0
    rows = session.execute(
        select(DiscoveryJobResult).where(
            DiscoveryJobResult.job_id == job.id,
            DiscoveryJobResult.qualification_status == "confirmed",
        )
    ).scalars().all()
    seen_companies: set[int] = set()
    for r in rows:
        company = None
        if r.customer_domain:
            company = session.execute(
                select(Company).where(Company.normalized_domain == r.customer_domain)
            ).scalar_one_or_none()
        if not company:
            company = session.execute(
                select(Company).where(Company.name == r.customer_name)
            ).scalar_one_or_none()
        if not company or company.id in seen_companies:
            continue
        seen_companies.add(company.id)
        try:
            report = enrich_lead_company(
                session,
                company.id,
                target_roles=target_roles,
                use_hunter=True,
                verify_emails=True,
            )
            count += report.decision_makers
        except Exception:
            continue
    return count


def run_agent_discovery(session: Session, job_id: int, *, cancel_flag: dict) -> None:
    job = session.get(DiscoveryJob, job_id)
    if not job:
        return

    config_data = json.loads(job.config_json) if job.config_json else {}
    config = JobConfig.from_dict(
        {**config_data, "search_query": job.search_query or config_data.get("search_query", "")}
    )
    description = config.description or job.search_query or ""

    job.status = DiscoveryJobStatus.RUNNING.value
    job.started_at = datetime.now(timezone.utc)
    job.progress_percent = 5
    job.progress_message = "AI agent planning strategy…"
    job.error_message = None
    session.commit()

    agent_log: list[str] = []

    def log(msg: str) -> None:
        agent_log.append(msg[:500])
        job.progress_message = msg[:2000]
        session.commit()

    plan = plan_agent_strategy(
        session,
        description=description,
        country_ids=config.target_countries,
        industry=config.industry,
        allow_ai=True,
    )
    job.agent_plan_json = json.dumps(plan.to_dict())
    session.commit()
    log(f"Strategy: {plan.strategy_type} (planner: {plan.planner})")

    fetcher = HttpFetcher(min_delay_seconds=0.3)
    leads_created = 0
    leads_updated = 0
    people_found = 0
    source_attempts: list[str] = []

    # --- Direct / startup / hiring / mixed: Wikipedia API (working public source) ---
    if plan.strategy_type in ("direct_company", "startup", "hiring_signals", "mixed"):
        for q in plan.search_queries[:3]:
            if cancel_flag.get("cancelled"):
                break
            log(f"Wikipedia API search: {q}")
            source_attempts.append(f"wikipedia_api:{q}")
            time.sleep(0.5)
            try:
                hits = wikipedia_search_companies(q, limit=3)
            except Exception as exc:
                log(f"Wikipedia API error: {exc}")
                continue
            for hit in hits:
                if WIKI_SKIP_TITLES.search(hit["name"]):
                    continue
                if not re.search(r"\(company\)|, Inc\.|Ltd\.|GmbH|PLC", hit["name"], re.I):
                    if plan.strategy_type in ("direct_company", "startup"):
                        continue
                if _is_likely_agency(hit["name"], hit["snippet"]) and plan.strategy_type != "agency_case_studies":
                    log(f"Skip likely agency/article: {hit['name']}")
                    continue
                score, expl = _score_relevance(plan.strategy_type, hit["name"], hit["snippet"])
                if score < 30:
                    continue
                website = None
                try:
                    website = wikipedia_company_website(hit["name"])
                except Exception as exc:
                    log(f"Wikipedia website lookup skipped for {hit['name']}: {exc}")
                company, is_new = upsert_lead_company(
                    session,
                    name=hit["name"],
                    website=website,
                    country=_country_label(plan.country_ids),
                    description=hit["snippet"],
                    relevance_score=score,
                    qualification_explanation=expl,
                    possible_software_needs="; ".join(plan.pomvix_services[:3]),
                    outreach_readiness="partial" if website else "not_ready",
                    source_type="wikipedia_api",
                    source_url=hit["source_url"],
                    snippet=hit["snippet"],
                    discovery_job_id=job.id,
                    lead_search_profile_id=job.lead_search_profile_id,
                )
                if is_new:
                    leads_created += 1
                else:
                    leads_updated += 1
                if company.website:
                    people_found += _enrich_company_people(
                        session,
                        company,
                        fetcher,
                        plan.target_roles,
                        job.id,
                        job.lead_search_profile_id,
                    )
            session.commit()

        if leads_created + leads_updated == 0:
            for gq in ("saas", "fintech", "automation"):
                if cancel_flag.get("cancelled"):
                    break
                log(f"GitHub organization search: {gq}")
                source_attempts.append(f"github_api:{gq}")
                try:
                    gh_hits = github_search_organizations(gq, limit=5)
                except Exception as exc:
                    log(f"GitHub API error: {exc}")
                    continue
                for hit in gh_hits:
                    score, expl = _score_relevance(plan.strategy_type, hit["name"], hit["snippet"])
                    if score < 25:
                        continue
                    company, is_new = upsert_lead_company(
                        session,
                        name=hit["name"],
                        website=hit.get("website"),
                        country=_country_label(plan.country_ids),
                        description=hit["snippet"],
                        relevance_score=max(score, 35),
                        qualification_explanation=expl + " (GitHub org — verify company website)",
                        possible_software_needs="; ".join(plan.pomvix_services[:3]),
                        outreach_readiness="partial",
                        source_type="github_api",
                        source_url=hit["source_url"],
                        snippet=hit["snippet"],
                        discovery_job_id=job.id,
                        lead_search_profile_id=job.lead_search_profile_id,
                    )
                    if is_new:
                        leads_created += 1
                    else:
                        leads_updated += 1
                session.commit()
                if leads_created + leads_updated >= 3:
                    break

    # --- Agency case studies path (existing crawler) ---
    if plan.strategy_type in ("agency_case_studies", "mixed") or config.seed_urls:
        log("Running agency case study discovery pipeline…")
        source_attempts.append("agency_case_study_crawl")
        run_agency_crawl_pipeline(session, job_id, cancel_flag=cancel_flag)
        session.refresh(job)
        from app.discovery.pipeline import _refresh_job_counts

        _refresh_job_counts(session, job)
        c, u = _sync_discovery_results_to_leads(session, job)
        leads_created += c
        leads_updated += u
        people_found += _enrich_confirmed_case_study_leads(session, job, fetcher, plan.target_roles)
        session.commit()

    total_leads = session.scalar(select(func.count(Company.id))) or 0
    qualified = (
        session.scalar(
            select(func.count(Company.id)).where(Company.relevance_score.isnot(None), Company.relevance_score >= 30)
        )
        or 0
    )

    job.agent_log_json = json.dumps({"steps": agent_log, "sources_tried": source_attempts})
    from app.discovery.pipeline import _refresh_job_counts

    _refresh_job_counts(session, job)
    job.companies_found = leads_created + leads_updated

    if leads_created == 0 and leads_updated == 0 and job.qualified_customers_found == 0:
        job.status = DiscoveryJobStatus.FAILED.value
        job.completion_detail = "blocked"
        if plan.strategy_type == "agency_case_studies":
            job.error_message = (
                "No client leads saved. Public web search may be blocked; agency portfolio crawl found no "
                "qualifying client companies. See agent log for sources tried."
            )
        else:
            job.error_message = (
                "No leads saved. Public web search may be blocked; Wikipedia returned no qualifying companies; "
                "agency crawl found no case study customers. See agent log for sources tried."
            )
        log(job.error_message)
    elif leads_created + leads_updated == 0 and job.qualified_customers_found > 0:
        job.status = DiscoveryJobStatus.COMPLETED.value
        job.completion_detail = "completed_limited"
        job.progress_message = (
            f"Found {job.qualified_customers_found} qualified client(s) in case studies but none "
            f"passed CRM relevance filters. Raw candidates: {job.raw_candidates_found}."
        )
    elif leads_created + leads_updated < 3:
        job.status = DiscoveryJobStatus.COMPLETED.value
        job.completion_detail = "completed_limited"
        job.progress_message = f"Completed with limited results. Leads created: {leads_created}, updated: {leads_updated}."
    else:
        job.status = DiscoveryJobStatus.COMPLETED.value
        job.completion_detail = "completed"
        job.progress_message = f"Completed. Leads created: {leads_created}, updated: {leads_updated}, people: {people_found}."

    job.progress_percent = 100
    job.finished_at = datetime.now(timezone.utc)
    session.commit()
    fetcher.close()

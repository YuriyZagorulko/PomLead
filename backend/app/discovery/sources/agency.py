from __future__ import annotations

from urllib.parse import urljoin, urlparse

from app.core.domain import normalize_domain
from app.core.enums import DiscoverySourceType
from app.discovery.base import DiscoverySource, SourceContext
from app.discovery.crawl.case_study import (
    extract_agency_name,
    find_case_study_links,
    parse_case_study_page,
)
from app.discovery.extraction.client_qualification import _is_portfolio_index_url as _is_portfolio_index
from app.discovery.types import DiscoveryFinding, ExtractedCaseStudy, JobConfig


def _agency_site_urls(config: JobConfig, search_urls: list[str]) -> list[str]:
    urls = list(config.seed_urls)
    for u in search_urls:
        if u not in urls:
            urls.append(u)
    return urls[: config.max_agencies]


class AgencyCaseStudySource(DiscoverySource):
    source_type = DiscoverySourceType.AGENCY_CASE_STUDY.value
    label = "Agency case studies"

    def discover(self, config: JobConfig, ctx: SourceContext) -> list[DiscoveryFinding]:
        return _run_agency_crawl(config, ctx, self.source_type)


class AgencyPortfolioSource(DiscoverySource):
    source_type = DiscoverySourceType.AGENCY_PORTFOLIO.value
    label = "Agency portfolios"

    def discover(self, config: JobConfig, ctx: SourceContext) -> list[DiscoveryFinding]:
        return _run_agency_crawl(config, ctx, self.source_type)


class CustomerStoriesSource(DiscoverySource):
    source_type = DiscoverySourceType.CUSTOMER_STORIES.value
    label = "Customer stories"

    def discover(self, config: JobConfig, ctx: SourceContext) -> list[DiscoveryFinding]:
        return _run_agency_crawl(config, ctx, self.source_type)


class ManualUrlSource(DiscoverySource):
    source_type = DiscoverySourceType.MANUAL_URL.value
    label = "Manual seed URLs"

    def discover(self, config: JobConfig, ctx: SourceContext) -> list[DiscoveryFinding]:
        if not config.seed_urls:
            ctx.log("No seed URLs provided for manual discovery.")
            return []
        return _run_agency_crawl(config, ctx, self.source_type)


class CompanyDirectorySource(DiscoverySource):
    source_type = DiscoverySourceType.COMPANY_DIRECTORY.value
    label = "Company directories"

    def discover(self, config: JobConfig, ctx: SourceContext) -> list[DiscoveryFinding]:
        ctx.log("Company directory source is not yet connected to a public directory API.")
        return []


def _run_agency_crawl(config: JobConfig, ctx: SourceContext, source_type: str) -> list[DiscoveryFinding]:
    findings: list[DiscoveryFinding] = []
    agency_urls = _agency_site_urls(config, [])
    pages_budget = config.max_pages

    for agency_url in agency_urls:
        if ctx.cancel_check():
            break
        if pages_budget <= 0:
            break

        status, html, err = ctx.fetcher.fetch(agency_url)
        if err or not html:
            ctx.log(f"Skip agency {agency_url}: {err}")
            continue

        agency_name = extract_agency_name(agency_url, html)
        case_links = find_case_study_links(agency_url, html, limit=pages_budget)

        if not case_links:
            parsed = parse_case_study_page(
                page_url=agency_url,
                html=html,
                agency_name=agency_name,
                agency_website=agency_url,
                source_type=source_type,
            )
            if parsed:
                findings.extend(_case_study_to_findings(parsed, config))
                pages_budget -= 1
            continue

        # Skip parsing the portfolio index as a case study when detail links exist.
        detail_links = [u for u in case_links if not _is_portfolio_index(u)]
        detail_links.sort(key=lambda u: len(urlparse(u).path))
        per_agency_limit = min(pages_budget, max(8, config.max_pages // max(len(agency_urls), 1)))
        for link in detail_links[:per_agency_limit]:
            if ctx.cancel_check() or pages_budget <= 0:
                break
            if "/testimonials" in link.lower():
                continue
            st, page_html, page_err = ctx.fetcher.fetch(link)
            pages_budget -= 1
            if page_err or not page_html:
                ctx.log(f"Skip case study {link}: {page_err}")
                continue
            parsed = parse_case_study_page(
                page_url=link,
                html=page_html,
                agency_name=agency_name,
                agency_website=agency_url,
                source_type=source_type,
            )
            if parsed:
                findings.extend(_case_study_to_findings(parsed, config))

    return findings


def _case_study_to_findings(case: ExtractedCaseStudy, config: JobConfig) -> list[DiscoveryFinding]:
    from datetime import datetime, timezone

    out: list[DiscoveryFinding] = []
    for customer in case.customers:
        domain = customer.normalized_domain or normalize_domain(customer.customer_website)
        if config.min_case_study_age_days and case.published_at:
            age = datetime.now(timezone.utc) - case.published_at
            if age.days < config.min_case_study_age_days:
                continue
        out.append(
            DiscoveryFinding(
                source_type=case.source_type,
                agency_name=case.agency_name,
                agency_website=case.agency_website,
                customer_name=customer.customer_name,
                customer_website=customer.customer_website,
                customer_domain=domain,
                case_study_url=case.url,
                project_description=case.project_description,
                source_excerpt=customer.evidence_text or customer.source_excerpt or case.source_excerpt,
                published_at=case.published_at,
                evidence_type=customer.evidence_type,
                evidence_text=customer.evidence_text,
                extraction_confidence=customer.extraction_confidence,
                relationship_confirmed=customer.relationship_confirmed,
                qualification_status=customer.qualification_status,
                entity_kind=customer.entity_kind,
            )
        )
    return out

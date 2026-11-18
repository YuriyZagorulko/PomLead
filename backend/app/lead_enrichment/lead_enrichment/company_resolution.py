from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain import normalize_domain
from app.discovery.crawl.fetcher import HttpFetcher
from app.discovery.sources.wikipedia_api import wikipedia_company_website, wikipedia_search_companies
from app.models import Company
from app.models.leads import LeadProvenanceRecord
from app.lead_enrichment.wikidata import wikidata_company_profile


@dataclass
class CompanyResolutionResult:
    website: str | None = None
    normalized_domain: str | None = None
    confidence: str = "low"
    status: str = "unresolved"
    source_urls: list[str] = field(default_factory=list)
    evidence: str = ""
    methods_tried: list[str] = field(default_factory=list)


def _name_tokens(name: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[a-zA-Z0-9]{3,}", name)}


def _domain_name_score(company_name: str, domain: str, page_html: str | None) -> int:
    score = 0
    tokens = _name_tokens(company_name)
    dom_base = domain.split(".")[0].lower()
    if any(t in dom_base or dom_base in t for t in tokens):
        score += 40
    if page_html:
        soup = BeautifulSoup(page_html, "lxml")
        title = (soup.title.string if soup.title and soup.title.string else "") or ""
        og = soup.find("meta", property="og:site_name")
        og_name = (og.get("content") or "") if og else ""
        blob = f"{title} {og_name}".lower()
        hits = sum(1 for t in tokens if t in blob)
        score += min(40, hits * 15)
    return score


def _validate_candidate(
    fetcher: HttpFetcher,
    company_name: str,
    website: str,
    *,
    min_score: int = 35,
) -> tuple[str | None, str | None, int, str]:
    domain = normalize_domain(website)
    if not domain:
        return None, None, 0, "invalid URL"
    url = website if website.startswith("http") else f"https://{domain}"
    st, html, err = fetcher.fetch(url)
    if err or not html or (st and st >= 400):
        return None, None, 0, err or f"HTTP {st}"
    score = _domain_name_score(company_name, domain, html)
    if score < min_score:
        return None, None, score, f"name/domain match score {score} below threshold"
    return url, domain, score, "homepage title/metadata matches company name"


def _guess_domains_from_name(name: str) -> list[str]:
    slug = re.sub(r"[^a-z0-9]+", "", name.lower())
    if len(slug) < 2:
        return []
    bases = [slug, slug.replace(" ", "")]
    out: list[str] = []
    for base in bases:
        for tld in ("com", "io", "co", "eu", "net"):
            out.append(f"https://www.{base}.{tld}")
            out.append(f"https://{base}.{tld}")
    return out


def _case_study_urls(session: Session, company_id: int) -> list[str]:
    rows = session.execute(
        select(LeadProvenanceRecord.source_url).where(
            LeadProvenanceRecord.entity_type == "company",
            LeadProvenanceRecord.entity_id == company_id,
            LeadProvenanceRecord.source_url.isnot(None),
        )
    ).all()
    return [r[0] for r in rows if r[0]]


def resolve_company_website(
    session: Session,
    company: Company,
    fetcher: HttpFetcher,
) -> CompanyResolutionResult:
    result = CompanyResolutionResult(methods_tried=[])

    if company.website and company.normalized_domain and not company.manually_locked:
        if (
            company.domain_resolution_status == "resolved"
            and company.domain_confidence == "high"
        ):
            result.website = company.website
            result.normalized_domain = company.normalized_domain
            result.confidence = company.domain_confidence or "medium"
            result.status = "resolved"
            result.evidence = "Existing high-confidence website on company record"
            return result

    if company.website and company.normalized_domain:
        url, domain, score, ev = _validate_candidate(fetcher, company.name, company.website)
        if url and domain:
            result.website = url
            result.normalized_domain = domain
            result.confidence = "high" if score >= 55 else "medium"
            result.status = "resolved"
            result.evidence = ev
            result.source_urls.append(url)
            return result

    result.methods_tried.append("wikidata_api")
    try:
        wd = wikidata_company_profile(company.name)
    except Exception as exc:
        wd = None
        result.evidence = f"Wikidata lookup failed: {exc}"
    if wd and wd.get("website"):
        url, domain, score, ev = _validate_candidate(fetcher, company.name, wd["website"], min_score=25)
        if not url:
            url = wd["website"]
            domain = normalize_domain(url)
            score = 60
            ev = f"Wikidata official website ({wd.get('wikidata_id')})"
        if url and domain:
            result.website = url if url.startswith("http") else f"https://{domain}"
            result.normalized_domain = domain
            result.confidence = "high" if score >= 50 else "medium"
            result.status = "resolved"
            result.evidence = ev
            result.source_urls.extend([wd["source_url"], result.website])
            return result

    result.methods_tried.append("wikipedia_api")
    try:
        hits = wikipedia_search_companies(company.name, limit=5)
    except Exception as exc:
        hits = []
        result.evidence = f"Wikipedia search failed: {exc}"
    for hit in hits:
        title = hit["name"]
        if _name_tokens(company.name) & _name_tokens(title):
            result.methods_tried.append(f"wikipedia_page:{title}")
            try:
                site = wikipedia_company_website(title)
            except Exception:
                site = None
            if site:
                url, domain, score, ev = _validate_candidate(fetcher, company.name, site)
                if url and domain:
                    result.website = url
                    result.normalized_domain = domain
                    result.confidence = "high" if score >= 50 else "medium"
                    result.status = "resolved"
                    result.evidence = f"Wikipedia ({title}): {ev}"
                    result.source_urls.extend([hit["source_url"], url])
                    return result

    result.methods_tried.append("domain_guess")
    for guess in _guess_domains_from_name(company.name):
        url, domain, score, ev = _validate_candidate(fetcher, company.name, guess, min_score=40)
        if url and domain:
            result.website = url
            result.normalized_domain = domain
            result.confidence = "medium" if score >= 50 else "low"
            result.status = "resolved"
            result.evidence = f"Domain guess validated: {ev}"
            result.source_urls.append(url)
            return result

    result.methods_tried.append("provenance_case_studies")
    for cs_url in _case_study_urls(session, company.id):
        result.source_urls.append(cs_url)

    result.status = "unresolved"
    result.evidence = (
        "Could not validate an official website from Wikipedia, domain guesses, or existing URL. "
        f"Sources checked: {', '.join(result.methods_tried)}."
    )
    return result


def apply_resolution_to_company(
    session: Session,
    company: Company,
    resolution: CompanyResolutionResult,
) -> None:
    if company.manually_locked:
        return
    if resolution.website and resolution.normalized_domain:
        dup = session.execute(
            select(Company).where(
                Company.normalized_domain == resolution.normalized_domain,
                Company.id != company.id,
            )
        ).scalar_one_or_none()
        if not dup:
            company.website = resolution.website
            company.normalized_domain = resolution.normalized_domain
    company.domain_confidence = resolution.confidence
    company.domain_resolution_status = resolution.status
    if resolution.source_urls:
        urls = (company.source_urls or "").split("\n")
        for u in resolution.source_urls:
            if u and u not in urls:
                urls.append(u)
        company.source_urls = "\n".join(u for u in urls if u)


def resolution_to_dict(resolution: CompanyResolutionResult) -> dict:
    return {
        "website": resolution.website,
        "normalized_domain": resolution.normalized_domain,
        "confidence": resolution.confidence,
        "status": resolution.status,
        "source_urls": resolution.source_urls,
        "evidence": resolution.evidence,
        "methods_tried": resolution.methods_tried,
    }

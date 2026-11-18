from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain import normalize_domain
from app.discovery.crawl.fetcher import HttpFetcher
from app.lead_enrichment.company_resolution import _guess_domains_from_name, _validate_candidate
from app.models import Company


@dataclass
class WebsiteResolution:
    website_url: str | None = None
    resolved_domain: str | None = None
    method: str = "unresolved"
    confidence: str = "low"
    evidence: str = ""
    needs_review: bool = False


def resolve_official_website(
    session: Session,
    fetcher: HttpFetcher,
    *,
    company_name: str | None,
    prospeo_domain: str | None,
    country: str | None,
) -> WebsiteResolution:
    name = (company_name or "").strip()
    domain = normalize_domain(prospeo_domain or "")
    if domain:
        url = f"https://{domain}"
        validated_url, validated_domain, score, ev = _validate_candidate(fetcher, name or domain, url, min_score=25)
        if validated_url and validated_domain:
            conf = "high" if score >= 55 else "medium"
            return WebsiteResolution(
                website_url=validated_url,
                resolved_domain=validated_domain,
                method="prospeo_domain",
                confidence=conf,
                evidence=ev,
            )
        return WebsiteResolution(
            resolved_domain=domain,
            website_url=url,
            method="prospeo_domain_unverified",
            confidence="low",
            evidence=ev or "Domain from people search could not be verified on homepage",
            needs_review=True,
        )

    if name:
        rows = session.execute(
            select(Company).where(Company.name.ilike(name)).limit(3)
        ).scalars().all()
        for co in rows:
            if co.normalized_domain and co.domain_resolution_status == "resolved":
                return WebsiteResolution(
                    website_url=co.website,
                    resolved_domain=co.normalized_domain,
                    method="crm_company_record",
                    confidence=co.domain_confidence or "medium",
                    evidence="Matched existing CRM company record",
                )

    if name:
        for guess in _guess_domains_from_name(name)[:6]:
            validated_url, validated_domain, score, ev = _validate_candidate(fetcher, name, guess, min_score=40)
            if validated_url and validated_domain:
                return WebsiteResolution(
                    website_url=validated_url,
                    resolved_domain=validated_domain,
                    method="name_guess",
                    confidence="medium" if score >= 50 else "low",
                    evidence=ev,
                    needs_review=score < 50,
                )

    if name:
        return WebsiteResolution(
            method="unresolved",
            confidence="low",
            evidence=f"Could not resolve website for {name!r}" + (f" ({country})" if country else ""),
            needs_review=True,
        )
    return WebsiteResolution(method="unresolved", needs_review=True, evidence="Missing company name and domain")

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import DEFAULT_TARGET_ROLES, EnrichmentStatus
from app.discovery.crawl.fetcher import HttpFetcher
from app.email_enrichment.factory import get_hunter_provider, get_verifier_provider
from app.email_enrichment.pipeline import _apply_verification, _try_email_finder
from app.email_enrichment.provider_cache import recent_domain_search_done
from app.email_enrichment.providers.base import DiscoveredPerson
from app.email_enrichment.providers.hunter_errors import HunterApiError
from app.email_enrichment.public_website import discover_public_contacts
from app.email_enrichment.roles import make_person_key, normalize_role, role_matches_targets
from app.lead_enrichment.company_resolution import (
    CompanyResolutionResult,
    apply_resolution_to_company,
    resolution_to_dict,
    resolve_company_website,
)
from app.lead_enrichment.persist import finalize_enrichment_status, persist_discovered_person
from app.lead_enrichment.wikidata import wikidata_company_profile
from app.lead_enrichment.phones import discover_public_phones
from app.models import Company, Contact


@dataclass
class EnrichmentReport:
    company_id: int
    company_name: str
    website: str | None = None
    resolution: dict = field(default_factory=dict)
    decision_makers: int = 0
    linkedin_count: int = 0
    email_count: int = 0
    verified_email_count: int = 0
    phone_count: int = 0
    people: list[dict] = field(default_factory=list)
    sources_tried: list[str] = field(default_factory=list)
    status: str = EnrichmentStatus.NOT_ENRICHED.value
    notes: str = ""


def enrich_lead_company(
    session: Session,
    company_id: int,
    *,
    target_roles: list[str] | None = None,
    use_hunter: bool = True,
    verify_emails: bool = True,
    force_refresh: bool = False,
) -> EnrichmentReport:
    company = session.get(Company, company_id)
    if not company:
        raise ValueError(f"Company {company_id} not found")

    targets = target_roles or [r.value for r in DEFAULT_TARGET_ROLES]
    report = EnrichmentReport(company_id=company.id, company_name=company.name)
    company.enrichment_status = EnrichmentStatus.IN_PROGRESS.value
    session.commit()

    fetcher = HttpFetcher(min_delay_seconds=0.35)
    detail: dict = {"started_at": datetime.now(timezone.utc).isoformat(), "sources_tried": []}

    try:
        resolution = resolve_company_website(session, company, fetcher)
        apply_resolution_to_company(session, company, resolution)
        report.resolution = resolution_to_dict(resolution)
        report.website = company.website
        detail["resolution"] = report.resolution
        detail["sources_tried"].extend(resolution.methods_tried)
        report.sources_tried.extend(resolution.methods_tried)

        hunter = None
        verifier = None
        if use_hunter:
            try:
                hunter = get_hunter_provider(session)
                detail["sources_tried"].append("hunter_optional")
            except Exception as exc:
                detail["hunter"] = f"skipped: {exc}"
            if verify_emails:
                try:
                    verifier = get_verifier_provider(session)
                except Exception as exc:
                    detail["verification"] = f"skipped: {exc}"
                    verify_emails = False

        people: list[DiscoveredPerson] = []
        domain = company.normalized_domain

        if company.website:
            detail["sources_tried"].append("public_website_team_pages")
            report.sources_tried.append("public_website_team_pages")
            try:
                raw_people = discover_public_contacts(company.website, fetcher, targets)
                for p in raw_people:
                    p.audit = {**(p.audit or {}), "team_page": True, "confidence": "medium"}
                    if p.linkedin_url:
                        p.audit["linkedin_on_team_page"] = True
                people.extend(raw_people)
            except Exception as exc:
                detail["public_website_error"] = str(exc)[:500]

        detail["sources_tried"].append("wikidata_api")
        report.sources_tried.append("wikidata_api")
        try:
            wd = wikidata_company_profile(company.name)
        except Exception as exc:
            wd = None
            detail["wikidata_error"] = str(exc)[:300]
        if wd:
            detail["wikidata"] = {"id": wd.get("wikidata_id"), "label": wd.get("label")}
            if wd.get("website") and not company.manually_locked:
                from app.core.domain import normalize_domain as nd

                wd_domain = nd(wd["website"])
                if not company.website or (wd_domain and wd_domain != company.normalized_domain):
                    wd_res = CompanyResolutionResult(
                        website=wd["website"],
                        normalized_domain=wd_domain,
                        confidence="high",
                        status="resolved",
                        source_urls=[wd["source_url"], wd["website"]],
                        evidence="Wikidata P856 official website",
                        methods_tried=["wikidata_api"],
                    )
                    apply_resolution_to_company(session, company, wd_res)
                    domain = company.normalized_domain
                    report.website = company.website
            for wp in wd.get("people") or []:
                name = wp.get("name") or ""
                parts = name.split()
                if len(parts) < 2:
                    continue
                fn, ln = parts[0], " ".join(parts[1:])
                role_key = wp.get("normalized_role") or "other"
                title_map = {
                    "ceo": "Chief Executive Officer",
                    "coo": "Chief Operating Officer",
                    "chairperson": "Chairperson",
                }
                person = DiscoveredPerson(
                    first_name=fn,
                    last_name=ln,
                    full_name=name,
                    job_title=title_map.get(role_key, role_key.replace("_", " ").title()),
                    email=None,
                    linkedin_url=None,
                    source_url=wp.get("source_url"),
                    discovery_provider="wikidata",
                    discovery_method="wikidata_public_record",
                    email_status="unknown",
                    audit={
                        "wikidata_id": wp.get("wikidata_id"),
                        "confidence": "medium",
                        "team_page": False,
                    },
                )
                people.append(person)

        detail["people_attempted"] = True
        phones: list[dict] = []
        if company.website:
            detail["sources_tried"].append("public_contact_phones")
            phones = discover_public_phones(company.website, fetcher)

        company_phone = phones[0]["number"] if phones else None
        phone_url = phones[0]["source_url"] if phones else None

        if hunter and domain and not recent_domain_search_done(session, domain, force_refresh):
            detail["sources_tried"].append("hunter_domain_search")
            try:
                for hp in hunter.domain_search(domain, limit=8):
                    norm = normalize_role(hp.job_title)
                    if not role_matches_targets(norm, targets):
                        continue
                    hp.audit = {"hunter_domain_search": True}
                    people.append(hp)
            except HunterApiError as exc:
                detail["hunter_domain_search"] = exc.message

        phone_assigned = False
        seen_keys: set[str] = set()
        for person in people:
            norm = normalize_role(person.job_title)
            if person.discovery_method == "wikidata_public_record":
                pass
            elif not role_matches_targets(norm, targets) and not person.email:
                continue
            pk = make_person_key(company.id, person.first_name, person.last_name) or person.email or ""
            if pk in seen_keys:
                continue
            seen_keys.add(pk)

            if (
                hunter
                and domain
                and not person.email
                and person.first_name
                and person.last_name
            ):
                finder = _try_email_finder(
                    session,
                    hunter=hunter,
                    domain=domain,
                    first_name=person.first_name,
                    last_name=person.last_name,
                    person_key=make_person_key(company.id, person.first_name, person.last_name) or "",
                    company_id=company.id,
                    force_refresh=force_refresh,
                    base_person=person,
                )
                if finder and finder.person.email:
                    person = finder.person

            if person.email and verify_emails and verifier:
                _apply_verification(
                    session,
                    person,
                    verify=True,
                    verifier=verifier,
                    force_refresh=force_refresh,
                    company_id=company.id,
                )

            contact = persist_discovered_person(
                session,
                company,
                person,
                company_phone=company_phone if company_phone and not phone_assigned else None,
                phone_source_url=phone_url if company_phone and not phone_assigned else None,
            )
            if contact and company_phone and not phone_assigned:
                phone_assigned = True
            if not contact:
                continue

            report.people.append(
                {
                    "name": " ".join(filter(None, [contact.first_name, contact.last_name])),
                    "title": contact.job_title,
                    "normalized_role": contact.normalized_role,
                    "linkedin_url": contact.linkedin_url,
                    "linkedin_status": contact.linkedin_verification_status,
                    "email": contact.email,
                    "email_verification": person.verification_status,
                    "employment_status": contact.employment_verification_status,
                    "sources": [person.source_url] if person.source_url else [],
                }
            )

        session.commit()
        contacts = session.execute(select(Contact).where(Contact.company_id == company.id)).scalars().all()
        dm = [c for c in contacts if c.normalized_role and c.normalized_role != "other"]
        report.decision_makers = len(dm)
        report.linkedin_count = sum(1 for c in contacts if c.linkedin_url)
        report.email_count = sum(1 for c in contacts if c.email)
        report.verified_email_count = sum(
            1
            for c in contacts
            if c.email and (c.email_status == "verified" or getattr(c, "last_verification_date", None))
        )
        report.phone_count = sum(1 for c in contacts if c.phone) + (1 if company_phone else 0)
        detail["phones"] = phones
        detail["sources_tried"] = list(dict.fromkeys(detail["sources_tried"]))
        finalize_enrichment_status(session, company, detail)
        report.status = company.enrichment_status
        report.notes = resolution.evidence if not dm else ""
        session.commit()
        return report
    except Exception as exc:
        company.enrichment_status = EnrichmentStatus.FAILED.value
        company.enrichment_detail_json = json.dumps({"error": str(exc)[:2000]})
        company.last_enrichment_at = datetime.now(timezone.utc)
        session.commit()
        report.status = EnrichmentStatus.FAILED.value
        report.notes = str(exc)
        raise
    finally:
        fetcher.close()


def enrich_companies_batch(
    session: Session,
    company_ids: list[int],
    **kwargs,
) -> list[EnrichmentReport]:
    import time

    reports: list[EnrichmentReport] = []
    for cid in company_ids:
        try:
            reports.append(enrich_lead_company(session, cid, **kwargs))
        except Exception as exc:
            reports.append(
                EnrichmentReport(
                    company_id=cid,
                    company_name=str(cid),
                    status=EnrichmentStatus.FAILED.value,
                    notes=str(exc),
                )
            )
        time.sleep(1.5)
    return reports

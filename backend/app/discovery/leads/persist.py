from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain import normalize_domain
from app.core.enums import EmailStatus, LeadStatus
from app.models import Company, Contact
from app.models.leads import LeadProvenanceRecord, LeadSearchCompanyLink


def upsert_lead_company(
    session: Session,
    *,
    name: str,
    website: str | None,
    country: str | None,
    description: str | None,
    relevance_score: int | None,
    qualification_explanation: str | None,
    possible_software_needs: str | None,
    outreach_readiness: str,
    source_type: str,
    source_url: str | None,
    snippet: str | None,
    discovery_job_id: int | None,
    lead_search_profile_id: int | None,
    confidence: str = "medium",
) -> tuple[Company, bool]:
    domain = normalize_domain(website) if website else None
    company = None
    if domain:
        company = session.execute(
            select(Company).where(Company.normalized_domain == domain)
        ).scalar_one_or_none()
    if not company and name:
        company = session.execute(
            select(Company).where(Company.name == name)
        ).scalar_one_or_none()

    created = False
    now = datetime.now(timezone.utc)
    if not company:
        company = Company(
            name=name[:512],
            website=website,
            normalized_domain=domain,
            country=country,
            description=description,
            relevance_score=relevance_score,
            qualification_explanation=qualification_explanation,
            possible_software_needs=possible_software_needs,
            outreach_readiness=outreach_readiness,
            lead_status=LeadStatus.NEW.value,
            discovery_date=now,
            first_discovered_at=now,
            last_seen_at=now,
        )
        session.add(company)
        session.flush()
        created = True
    else:
        if company.manually_locked:
            session.add(
                LeadProvenanceRecord(
                    entity_type="company",
                    entity_id=company.id,
                    source_type=source_type,
                    source_url=source_url,
                    discovery_job_id=discovery_job_id,
                    lead_search_profile_id=lead_search_profile_id,
                    snippet=snippet,
                    confidence=confidence,
                    created_at=now,
                )
            )
            return company, False
        company.last_seen_at = now
        if description and not company.description:
            company.description = description
        if relevance_score and (not company.relevance_score or relevance_score > company.relevance_score):
            company.relevance_score = relevance_score
            company.qualification_explanation = qualification_explanation
        if possible_software_needs and not company.possible_software_needs:
            company.possible_software_needs = possible_software_needs
        if outreach_readiness and company.outreach_readiness != "ready":
            company.outreach_readiness = outreach_readiness
        urls = (company.source_urls or "").split("\n")
        if source_url and source_url not in urls:
            urls.append(source_url)
            company.source_urls = "\n".join(u for u in urls if u)

    session.add(
        LeadProvenanceRecord(
            entity_type="company",
            entity_id=company.id,
            source_type=source_type,
            source_url=source_url,
            discovery_job_id=discovery_job_id,
            lead_search_profile_id=lead_search_profile_id,
            snippet=snippet,
            confidence=confidence,
            created_at=now,
        )
    )

    if lead_search_profile_id:
        link = session.execute(
            select(LeadSearchCompanyLink).where(
                LeadSearchCompanyLink.lead_search_profile_id == lead_search_profile_id,
                LeadSearchCompanyLink.company_id == company.id,
            )
        ).scalar_one_or_none()
        if not link:
            session.add(
                LeadSearchCompanyLink(
                    lead_search_profile_id=lead_search_profile_id,
                    company_id=company.id,
                    discovery_job_id=discovery_job_id,
                    created_at=now,
                )
            )

    session.flush()
    return company, created


def upsert_lead_contact(
    session: Session,
    *,
    company: Company,
    first_name: str | None,
    last_name: str | None,
    job_title: str | None,
    email: str | None,
    linkedin_url: str | None,
    phone: str | None,
    normalized_role: str | None,
    discovery_method: str,
    source_url: str | None,
    email_status: str = EmailStatus.UNKNOWN.value,
    discovery_job_id: int | None = None,
    lead_search_profile_id: int | None = None,
) -> Contact | None:
    if company.manually_locked:
        return None
    now = datetime.now(timezone.utc)
    if email:
        existing = session.execute(
            select(Contact).where(Contact.email == email.lower())
        ).scalar_one_or_none()
        if existing:
            if existing.manual_lock or existing.do_not_contact:
                return existing
            if linkedin_url and not existing.linkedin_url:
                existing.linkedin_url = linkedin_url
            return existing

    contact = Contact(
        company_id=company.id,
        first_name=first_name,
        last_name=last_name,
        job_title=job_title,
        email=email.lower() if email else None,
        linkedin_url=linkedin_url,
        phone=phone,
        phone_source_url=source_url if phone else None,
        normalized_role=normalized_role,
        email_status=email_status,
        discovery_method=discovery_method,
        source_urls=source_url,
    )
    session.add(contact)
    session.flush()
    session.add(
        LeadProvenanceRecord(
            entity_type="contact",
            entity_id=contact.id,
            source_type=discovery_method,
            source_url=source_url,
            discovery_job_id=discovery_job_id,
            lead_search_profile_id=lead_search_profile_id,
            confidence="medium",
            created_at=now,
        )
    )
    return contact

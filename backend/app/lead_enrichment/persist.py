from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import EmailStatus, EnrichmentStatus, LinkedInVerificationStatus
from app.discovery.leads.persist import upsert_lead_contact
from app.email_enrichment.providers.base import DiscoveredPerson
from app.email_enrichment.roles import make_person_key, normalize_role
from app.models import Company, Contact
from app.models.enrichment import ContactEmail


def _linkedin_status(person: DiscoveredPerson) -> str:
    if not person.linkedin_url:
        return LinkedInVerificationStatus.UNAVAILABLE.value
    if person.audit.get("linkedin_on_team_page"):
        return LinkedInVerificationStatus.VERIFIED.value
    return LinkedInVerificationStatus.LIKELY.value if person.linkedin_url else LinkedInVerificationStatus.UNVERIFIED.value


def _employment_status(person: DiscoveredPerson) -> str:
    if person.audit.get("team_page"):
        return "current"
    return "unverified"


def persist_discovered_person(
    session: Session,
    company: Company,
    person: DiscoveredPerson,
    *,
    company_phone: str | None = None,
    phone_source_url: str | None = None,
) -> Contact | None:
    if company.manually_locked:
        return None
    if not person.first_name and not person.last_name and not person.email:
        return None

    norm = normalize_role(person.job_title)
    linkedin_st = _linkedin_status(person)
    employment_st = _employment_status(person)

    if person.linkedin_url:
        by_li = session.execute(
            select(Contact).where(
                Contact.company_id == company.id,
                Contact.linkedin_url == person.linkedin_url,
            )
        ).scalar_one_or_none()
        if by_li:
            if by_li.manual_lock or by_li.do_not_contact:
                return by_li
            if not by_li.job_title and person.job_title:
                by_li.job_title = person.job_title
            if not by_li.normalized_role:
                by_li.normalized_role = norm.value
            by_li.linkedin_verification_status = linkedin_st
            by_li.employment_verification_status = employment_st
            return by_li

    pk = make_person_key(company.id, person.first_name, person.last_name)
    if pk:
        parts = pk.split(":")
        if len(parts) == 3:
            existing = session.execute(
                select(Contact).where(
                    Contact.company_id == company.id,
                    Contact.first_name.ilike(parts[1]),
                    Contact.last_name.ilike(parts[2]),
                )
            ).scalar_one_or_none()
            if existing:
                if existing.manual_lock or existing.do_not_contact:
                    return existing
                if person.email and not existing.email:
                    existing.email = person.email.lower()
                if person.linkedin_url and not existing.linkedin_url:
                    existing.linkedin_url = person.linkedin_url
                existing.linkedin_verification_status = linkedin_st
                existing.employment_verification_status = employment_st
                return existing

    contact = upsert_lead_contact(
        session,
        company=company,
        first_name=person.first_name,
        last_name=person.last_name,
        job_title=person.job_title,
        email=person.email,
        linkedin_url=person.linkedin_url,
        phone=company_phone,
        normalized_role=norm.value,
        discovery_method=person.discovery_method or "public_website",
        source_url=person.source_url,
        email_status=person.email_status or EmailStatus.UNKNOWN.value,
    )
    if contact:
        contact.linkedin_verification_status = linkedin_st
        contact.employment_verification_status = employment_st
        contact.discovery_confidence = person.audit.get("confidence", "medium")
        if company_phone and not contact.phone:
            contact.phone = company_phone
            contact.phone_source_url = phone_source_url
        if person.email:
            ce = session.execute(
                select(ContactEmail).where(ContactEmail.email == person.email.lower())
            ).scalar_one_or_none()
            if not ce:
                session.add(
                    ContactEmail(
                        contact_id=contact.id,
                        email=person.email.lower(),
                        email_status=person.email_status or EmailStatus.UNKNOWN.value,
                        discovery_provider=person.discovery_provider,
                        discovery_method=person.discovery_method,
                        source_url=person.source_url,
                        discovered_at=datetime.now(timezone.utc),
                        verification_status=person.verification_status,
                        is_primary=True,
                    )
                )
    return contact


def finalize_enrichment_status(session: Session, company: Company, detail: dict) -> None:
    contacts = session.execute(select(Contact).where(Contact.company_id == company.id)).scalars().all()
    decision_makers = [c for c in contacts if c.normalized_role and c.normalized_role != "other"]
    has_email = any(c.email for c in contacts)
    has_li = any(c.linkedin_url for c in contacts)
    has_phone = any(c.phone for c in contacts)

    if decision_makers and (has_email or has_li):
        status = EnrichmentStatus.ENRICHED.value
    elif decision_makers or has_email or has_li or has_phone:
        status = EnrichmentStatus.PARTIAL.value
    elif detail.get("people_attempted") and not decision_makers:
        status = EnrichmentStatus.NO_PUBLIC_CONTACTS.value
    else:
        status = EnrichmentStatus.PARTIAL.value if company.website else EnrichmentStatus.NO_PUBLIC_CONTACTS.value

    company.enrichment_status = status
    company.last_enrichment_at = datetime.now(timezone.utc)
    company.enrichment_detail_json = json.dumps(detail)[:12000]

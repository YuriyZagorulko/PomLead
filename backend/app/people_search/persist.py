from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import EmailStatus
from app.discovery.leads.persist import upsert_lead_company, upsert_lead_contact
from app.email_enrichment.roles import normalize_role
from app.models import Company, Contact, ContactEmail
from app.models.people_search import PeopleSearchResult
from app.people_search.dedupe import normalize_domain


def import_people_search_results(session: Session, result_ids: list[int]) -> dict[str, int]:
    imported = 0
    linked = 0
    skipped = 0
    rows = session.execute(select(PeopleSearchResult).where(PeopleSearchResult.id.in_(result_ids))).scalars().all()
    for row in rows:
        if row.import_status == "imported":
            skipped += 1
            continue
        domain = normalize_domain(row.company_domain)
        company = None
        if domain:
            existing = session.execute(select(Company).where(Company.website.ilike(f"%{domain}%"))).scalars().first()
            company = existing
        if not company and row.company_name:
            company = session.execute(select(Company).where(Company.name == row.company_name)).scalar_one_or_none()
        if not company:
            company, created = upsert_lead_company(
                session,
                name=row.company_name or domain or "Unknown company",
                website=f"https://{domain}" if domain else None,
                country=row.country,
                description=None,
                relevance_score=None,
                qualification_explanation=None,
                possible_software_needs=None,
                outreach_readiness="unknown",
                source_type="people_search",
                source_url=row.source_url,
                snippet=None,
                discovery_job_id=None,
                lead_search_profile_id=None,
            )
            if created:
                imported += 1
        if company.manually_locked:
            skipped += 1
            continue

        contact = None
        if row.contact_id:
            contact = session.get(Contact, row.contact_id)
        if not contact and row.email:
            contact = session.execute(select(Contact).where(Contact.email == row.email.lower())).scalar_one_or_none()
        if not contact and row.first_name and row.last_name:
            contact = session.execute(
                select(Contact).where(
                    Contact.company_id == company.id,
                    Contact.first_name == row.first_name,
                    Contact.last_name == row.last_name,
                )
            ).scalar_one_or_none()

        if contact and contact.manual_lock:
            row.import_status = "imported"
            row.contact_id = contact.id
            row.company_id = company.id
            linked += 1
            continue

        if not contact:
            contact = upsert_lead_contact(
                session,
                company=company,
                first_name=row.first_name,
                last_name=row.last_name,
                job_title=row.job_title,
                email=row.email if row.email else None,
                linkedin_url=row.linkedin_url,
                phone=None,
                normalized_role=(normalize_role(row.job_title or "").value if row.job_title else None),
                discovery_method="people_search",
                source_url=row.source_url,
                email_status=row.email_status or EmailStatus.UNKNOWN.value,
            )
            if contact:
                imported += 1
        else:
            if not contact.manual_lock:
                if not contact.job_title and row.job_title:
                    contact.job_title = row.job_title
                if not contact.linkedin_url and row.linkedin_url:
                    contact.linkedin_url = row.linkedin_url
                if not contact.email and row.email:
                    contact.email = row.email
                if row.lead_score and not contact.priority_score:
                    contact.priority_score = row.lead_score
                    contact.priority_explanation = row.lead_score_explanation
            linked += 1

        if contact and row.email:
            ce = session.execute(select(ContactEmail).where(ContactEmail.email == row.email.lower())).scalar_one_or_none()
            if not ce:
                session.add(
                    ContactEmail(
                        contact_id=contact.id,
                        email=row.email.lower(),
                        email_status=row.email_status,
                        discovery_provider=row.primary_provider,
                        discovery_method="people_search_enrichment",
                        source_url=row.source_url,
                        discovered_at=datetime.now(timezone.utc),
                        verification_status=row.email_verification_status,
                        is_primary=True,
                        audit_json=row.provider_attribution_json,
                    )
                )

        row.import_status = "imported"
        row.contact_id = contact.id if contact else None
        row.company_id = company.id

    session.flush()
    return {"imported": imported, "linked_existing": linked, "skipped": skipped}

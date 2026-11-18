from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain import normalize_domain
from app.core.enums import LeadStatus
from app.discovery.leads.persist import upsert_lead_company
from app.discovery.source_attribution import discovery_source_label, is_target_company_import_row
from app.discovery.types import DiscoveryFinding
from app.models import Company, DiscoveryJob
from app.models.discovery import Agency, CaseStudy, CaseStudyCustomer, DiscoveryJobResult


def update_job_progress(session: Session, job: DiscoveryJob, percent: int, message: str) -> None:
    job.progress_percent = percent
    job.progress_message = message
    session.commit()


def persist_finding(session: Session, job: DiscoveryJob, finding: DiscoveryFinding) -> DiscoveryJobResult:
    agency = _upsert_agency(session, finding)
    case_study = _upsert_case_study(session, agency, finding)
    existing_company = _find_company(session, finding.customer_domain)

    _upsert_case_study_customer(session, case_study, finding, existing_company)

    result = DiscoveryJobResult(
        job_id=job.id,
        source_type=finding.source_type,
        agency_id=agency.id,
        case_study_id=case_study.id,
        agency_name=finding.agency_name,
        customer_name=finding.customer_name,
        customer_domain=finding.customer_domain,
        customer_website=finding.customer_website,
        case_study_url=finding.case_study_url,
        project_description=finding.project_description,
        source_excerpt=finding.source_excerpt,
        published_at=finding.published_at,
        existing_company_id=existing_company.id if existing_company else None,
        import_status="skipped" if existing_company else "pending",
        qualification_status=getattr(finding, "qualification_status", None) or "raw_candidate",
        evidence_type=getattr(finding, "evidence_type", None),
        evidence_text=getattr(finding, "evidence_text", None) or finding.source_excerpt,
        relationship_confirmed=bool(getattr(finding, "relationship_confirmed", False)),
        extraction_confidence=getattr(finding, "extraction_confidence", None),
    )
    session.add(result)
    session.flush()
    if existing_company:
        _append_company_evidence(existing_company, finding)
    session.commit()
    return result


def import_job_results(session: Session, result_ids: list[int]) -> dict[str, int | list[int]]:
    imported = 0
    linked = 0
    rejected = 0
    company_ids: list[int] = []

    rows = session.execute(
        select(DiscoveryJobResult).where(DiscoveryJobResult.id.in_(result_ids))
    ).scalars().all()

    for row in rows:
        if row.import_status == "imported":
            linked += 1
            if row.existing_company_id:
                company_ids.append(row.existing_company_id)
            continue

        if not is_target_company_import_row(
            customer_name=row.customer_name,
            customer_domain=row.customer_domain,
            case_study_url=row.case_study_url,
            agency_name=row.agency_name,
            qualification_status=row.qualification_status,
            relationship_confirmed=row.relationship_confirmed,
        ):
            rejected += 1
            continue

        job = session.get(DiscoveryJob, row.job_id)
        profile_id = job.lead_search_profile_id if job else None
        source_label = discovery_source_label(
            agency_name=row.agency_name,
            case_study_url=row.case_study_url,
        )
        expl_parts = [
            f"Potential end-customer discovered via {source_label} case study.",
            f"Evidence: {row.evidence_type or 'unknown'}.",
        ]
        if row.evidence_text:
            expl_parts.append(row.evidence_text[:400])
        snippet = json.dumps(
            {
                "discovered_via": source_label,
                "agency_attribution": source_label,
                "case_study_url": row.case_study_url,
                "evidence_type": row.evidence_type,
            }
        )[:2000]

        company, is_new = upsert_lead_company(
            session,
            name=row.customer_name,
            website=row.customer_website or (f"https://{row.customer_domain}" if row.customer_domain else None),
            country=None,
            description=row.project_description,
            relevance_score=40,
            qualification_explanation=" ".join(expl_parts),
            possible_software_needs="Identified as agency case study client — verify fit for Pomvix services",
            outreach_readiness="partial" if row.customer_website or row.customer_domain else "not_ready",
            source_type="agency_case_study_client",
            source_url=row.case_study_url,
            snippet=snippet,
            discovery_job_id=row.job_id,
            lead_search_profile_id=profile_id,
            confidence=row.extraction_confidence or "medium",
        )

        row.existing_company_id = company.id
        row.import_status = "imported"
        company_ids.append(company.id)

        if is_new:
            imported += 1
        else:
            linked += 1

        if row.case_study_id:
            csc_rows = session.execute(
                select(CaseStudyCustomer).where(CaseStudyCustomer.case_study_id == row.case_study_id)
            ).scalars().all()
            for csc in csc_rows:
                if csc.normalized_domain == row.customer_domain or csc.customer_name == row.customer_name:
                    csc.company_id = company.id

    session.commit()
    return {
        "imported": imported,
        "linked_existing": linked,
        "rejected": rejected,
        "company_ids": sorted(set(company_ids)),
    }


def _find_company(session: Session, domain: str | None) -> Company | None:
    if not domain:
        return None
    return session.execute(select(Company).where(Company.normalized_domain == domain)).scalar_one_or_none()


def _upsert_agency(session: Session, finding: DiscoveryFinding) -> Agency:
    """Discovery-only agency record — never a CRM target company."""
    domain = normalize_domain(finding.agency_website)
    agency = None
    if domain:
        agency = session.execute(select(Agency).where(Agency.normalized_domain == domain)).scalar_one_or_none()
    if not agency:
        agency = Agency(
            name=finding.agency_name or domain or "Unknown agency",
            website=finding.agency_website,
            normalized_domain=domain,
        )
        session.add(agency)
        session.flush()
    return agency


def _upsert_case_study(session: Session, agency: Agency, finding: DiscoveryFinding) -> CaseStudy:
    url = finding.case_study_url or finding.agency_website or ""
    cs = session.execute(select(CaseStudy).where(CaseStudy.url == url)).scalar_one_or_none()
    if not cs:
        cs = CaseStudy(
            agency_id=agency.id,
            title=finding.customer_name,
            url=url,
            project_description=finding.project_description,
            source_excerpt=finding.source_excerpt,
            published_at=finding.published_at,
        )
        session.add(cs)
        session.flush()
    else:
        if finding.project_description and not cs.project_description:
            cs.project_description = finding.project_description
        if finding.source_excerpt:
            cs.source_excerpt = (cs.source_excerpt or "") + "\n" + finding.source_excerpt
    return cs


def _upsert_case_study_customer(
    session: Session,
    case_study: CaseStudy,
    finding: DiscoveryFinding,
    existing_company: Company | None,
) -> CaseStudyCustomer:
    domain = finding.customer_domain or normalize_domain(finding.customer_website)
    csc = None
    if domain:
        csc = session.execute(
            select(CaseStudyCustomer).where(
                CaseStudyCustomer.case_study_id == case_study.id,
                CaseStudyCustomer.normalized_domain == domain,
            )
        ).scalar_one_or_none()
    if not csc:
        csc = CaseStudyCustomer(
            case_study_id=case_study.id,
            company_id=existing_company.id if existing_company else None,
            customer_name=finding.customer_name,
            customer_website=finding.customer_website,
            normalized_domain=domain,
            source_url=finding.case_study_url or "",
            source_excerpt=finding.source_excerpt,
        )
        session.add(csc)
        session.flush()
    elif existing_company and not csc.company_id:
        csc.company_id = existing_company.id
    return csc


def _append_company_evidence(company: Company, finding: DiscoveryFinding) -> None:
    urls: list[str] = []
    if company.source_urls:
        urls = [u.strip() for u in company.source_urls.split("\n") if u.strip()]
    if finding.case_study_url and finding.case_study_url not in urls:
        urls.append(finding.case_study_url)
    company.source_urls = "\n".join(urls)
    if finding.project_description and not company.description:
        company.description = finding.project_description

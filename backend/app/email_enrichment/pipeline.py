from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.domain import normalize_domain
from app.core.enums import DiscoveryJobStatus, NormalizedRole
from app.discovery.crawl.fetcher import HttpFetcher
from app.email_enrichment.email_selection import is_generic_email, pick_preferred_email
from app.email_enrichment.factory import get_hunter_provider, get_verifier_provider
from app.email_enrichment.provider_cache import (
    get_stale_verification,
    log_api_call,
    recent_domain_search_done,
    recent_finder_success,
)
from app.email_enrichment.providers.base import DiscoveredPerson
from app.email_enrichment.providers.hunter_errors import HunterApiError
from app.email_enrichment.public_website import discover_public_contacts
from app.email_enrichment.roles import (
    compute_priority_score,
    make_person_key,
    normalize_role,
    role_matches_targets,
)
from app.models import Company, Contact
from app.models.enrichment import ContactDiscoveryJob, ContactDiscoveryLog, ContactDiscoveryResult, EmailVerificationHistory


def log_job(session: Session, job_id: int, message: str, level: str = "info") -> None:
    session.add(ContactDiscoveryLog(job_id=job_id, level=level, message=message[:4000]))
    job = session.get(ContactDiscoveryJob, job_id)
    if job:
        job.progress_message = message[:2000]
    session.commit()


@dataclass
class EmailCandidate:
    person: DiscoveredPerson
    email_finder_called: bool = False
    discovery_outcome: str = "new"
    methods_used: list[str] = field(default_factory=list)


def _apply_verification(
    session: Session,
    person: DiscoveredPerson,
    *,
    verify: bool,
    verifier,
    force_refresh: bool,
    company_id: int,
) -> None:
    if not person.email or not verify or not verifier:
        return
    cached = get_stale_verification(session, person.email, force_refresh)
    if cached:
        person.verification_status, person.verification_score, verified_at = cached
        person.audit["verification_reused"] = True
        person.audit["verified_at"] = verified_at.isoformat() if verified_at else None
        return
    try:
        v_status, v_score, audit = verifier.verify_email(person.email)
        person.verification_status = v_status
        person.verification_score = v_score
        person.audit["verification"] = audit
        person.audit["verification_reused"] = False
        session.add(
            EmailVerificationHistory(
                email=person.email.lower(),
                provider=verifier.name,
                status=v_status or "unknown",
                score=v_score,
                raw_json=json.dumps(audit)[:4000],
            )
        )
        log_api_call(
            session,
            company_id=company_id,
            provider=verifier.name,
            operation="email_verifier",
            email=person.email,
            success=True,
        )
    except HunterApiError as exc:
        person.verification_status = "error"
        person.audit["verification_error"] = exc.message
        log_api_call(
            session,
            company_id=company_id,
            provider=verifier.name if verifier else "hunter",
            operation="email_verifier",
            email=person.email,
            success=False,
            error_type=exc.error_type,
            error_message=exc.message,
        )


def _try_email_finder(
    session: Session,
    *,
    hunter,
    domain: str,
    first_name: str,
    last_name: str,
    person_key: str,
    company_id: int,
    force_refresh: bool,
    base_person: DiscoveredPerson,
) -> EmailCandidate | None:
    methods = list(base_person.audit.get("methods", [])) if base_person.audit else []
    if "public_website" not in methods:
        methods.append("public_website")

    reused = recent_finder_success(session, domain=domain, person_key=person_key, force_refresh=force_refresh)
    if reused and reused.email:
        p = DiscoveredPerson(
            first_name=first_name,
            last_name=last_name,
            full_name=f"{first_name} {last_name}",
            job_title=base_person.job_title,
            email=reused.email,
            linkedin_url=base_person.linkedin_url,
            source_url=base_person.source_url,
            discovery_provider="hunter",
            discovery_method="hunter_email_finder",
            email_status=reused.email_status,
            verification_status=reused.verification_status,
            verification_score=reused.verification_score,
            audit={**(json.loads(reused.audit_json) if reused.audit_json else {}), "reused_from_result_id": reused.id},
        )
        log_api_call(
            session,
            company_id=company_id,
            provider="hunter",
            operation="email_finder",
            domain=domain,
            person_key=person_key,
            email=reused.email,
            success=True,
            reused=True,
        )
        methods.append("hunter_email_finder")
        return EmailCandidate(p, email_finder_called=False, discovery_outcome="reused", methods_used=methods)

    if not hunter or not hunter.capabilities.email_finder:
        return None
    try:
        found = hunter.email_finder(domain=domain, first_name=first_name, last_name=last_name)
        log_api_call(
            session,
            company_id=company_id,
            provider="hunter",
            operation="email_finder",
            domain=domain,
            person_key=person_key,
            email=found.email if found else None,
            success=bool(found and found.email),
        )
        methods.append("hunter_email_finder")
        if not found or not found.email:
            return None
        found.job_title = found.job_title or base_person.job_title
        found.linkedin_url = found.linkedin_url or base_person.linkedin_url
        found.source_url = found.source_url or base_person.source_url
        found.audit = {**base_person.audit, **found.audit, "public_evidence_url": base_person.source_url}
        return EmailCandidate(found, email_finder_called=True, discovery_outcome="new", methods_used=methods)
    except HunterApiError as exc:
        log_api_call(
            session,
            company_id=company_id,
            provider="hunter",
            operation="email_finder",
            domain=domain,
            person_key=person_key,
            success=False,
            error_type=exc.error_type,
            error_message=exc.message,
        )
        log_job(session, base_person.audit.get("job_id") or 0, f"Email Finder error: {exc.message}", "warn")
        return None


def _collect_candidates_for_person(
    session: Session,
    *,
    base: DiscoveredPerson,
    company: Company,
    domain: str,
    hunter,
    force_refresh: bool,
) -> list[EmailCandidate]:
    candidates: list[EmailCandidate] = []
    methods = ["public_website"]

    if base.email:
        ec = EmailCandidate(base, discovery_outcome="new", methods_used=methods.copy())
        candidates.append(ec)

    person_key = make_person_key(company.id, base.first_name, base.last_name)
    if not base.email and base.first_name and base.last_name and person_key and hunter:
        finder_hit = _try_email_finder(
            session,
            hunter=hunter,
            domain=domain,
            first_name=base.first_name,
            last_name=base.last_name,
            person_key=person_key,
            company_id=company.id,
            force_refresh=force_refresh,
            base_person=base,
        )
        if finder_hit:
            candidates.append(finder_hit)
    elif base.email and base.first_name and base.last_name and person_key and hunter and not is_generic_email(base.email):
        pass
    elif not base.email:
        return candidates

    return candidates


def _persist_email_candidates(
    session: Session,
    job: ContactDiscoveryJob,
    company: Company,
    person_key: str | None,
    candidates: list[EmailCandidate],
    *,
    verify: bool,
    verifier,
    force_refresh: bool,
) -> None:
    if not candidates:
        return

    norm = normalize_role(candidates[0].person.job_title)
    ranked_inputs = []
    for c in candidates:
        if not c.person.email:
            continue
        _apply_verification(session, c.person, verify=verify, verifier=verifier, force_refresh=force_refresh, company_id=company.id)
        ranked_inputs.append(
            {
                "email": c.person.email.lower(),
                "role": norm.value,
                "verification_status": c.person.verification_status,
                "method": c.person.discovery_method,
                "has_name": bool(c.person.first_name and c.person.last_name),
            }
        )

    preferred_idx = pick_preferred_email(ranked_inputs)
    alternates = [c.person.email.lower() for i, c in enumerate(candidates) if c.person.email]

    for i, cand in enumerate(candidates):
        person = cand.person
        if not person.email:
            continue
        email_l = person.email.lower()
        v_provider = "hunter" if person.verification_status else None

        priority, explanation = compute_priority_score(
            normalized_role=norm,
            email_status=person.email_status,
            verification_status=person.verification_status,
            discovery_method=person.discovery_method,
            email=email_l,
            job_title=person.job_title,
            company_size=company.company_size,
        )
        if cand.discovery_outcome == "reused":
            explanation += "; Reused recent Email Finder result (no new credit)."

        existing_contact = session.execute(
            select(Contact).where(Contact.company_id == company.id, Contact.email == email_l)
        ).scalar_one_or_none()

        audit = {
            **person.audit,
            "methods_used": cand.methods_used,
            "email_finder_called": cand.email_finder_called,
            "discovery_outcome": cand.discovery_outcome,
        }

        result = ContactDiscoveryResult(
            job_id=job.id,
            company_id=company.id,
            first_name=person.first_name,
            last_name=person.last_name,
            job_title=person.job_title,
            normalized_role=norm.value,
            email=email_l,
            linkedin_url=person.linkedin_url,
            discovery_provider=person.discovery_provider,
            discovery_method=person.discovery_method,
            source_url=person.source_url,
            email_status=person.email_status,
            verification_status=person.verification_status,
            verification_score=person.verification_score,
            verification_provider=v_provider,
            verified_at=datetime.now(timezone.utc) if person.verification_status else None,
            priority_score=priority,
            priority_explanation=explanation,
            audit_json=json.dumps(audit)[:8000],
            import_status="skipped" if existing_contact else "pending",
            contact_id=existing_contact.id if existing_contact else None,
            person_key=person_key,
            is_preferred_email=(i == preferred_idx),
            email_finder_called=cand.email_finder_called,
            discovery_outcome=cand.discovery_outcome,
            methods_used=json.dumps(cand.methods_used),
            alternate_emails_json=json.dumps([e for e in alternates if e != email_l]),
        )
        session.add(result)


def run_contact_discovery_job(session: Session, job_id: int) -> None:
    job = session.get(ContactDiscoveryJob, job_id)
    if not job:
        return
    cfg = json.loads(job.config_json or "{}")
    company_ids: list[int] = cfg.get("company_ids") or []
    target_roles: list[str] = cfg.get("target_roles") or []
    providers: list[str] = cfg.get("providers") or ["hunter"]
    use_public: bool = cfg.get("use_public_website", True)
    use_domain_search: bool = cfg.get("use_hunter_domain_search", False)
    verify: bool = cfg.get("verify_emails", True)
    force_refresh: bool = cfg.get("force_refresh", False)

    job.status = DiscoveryJobStatus.RUNNING.value
    job.started_at = datetime.now(timezone.utc)
    job.companies_count = len(company_ids)
    job.progress_percent = 0
    session.commit()

    fetcher = HttpFetcher(min_delay_seconds=0.3)
    hunter = None
    verifier = None
    try:
        if "hunter" in providers:
            hunter = get_hunter_provider(session)
            log_job(session, job_id, f"Hunter enabled (mock={getattr(hunter, 'api_key', '') == 'mock'})")
        if verify:
            try:
                verifier = get_verifier_provider(session)
            except Exception as exc:
                log_job(session, job_id, f"Verification disabled: {exc}", "warn")
                verify = False
    except Exception as exc:
        job.status = DiscoveryJobStatus.FAILED.value
        job.error_message = str(exc)
        job.finished_at = datetime.now(timezone.utc)
        session.commit()
        fetcher.close()
        return

    total = max(len(company_ids), 1)
    seen_email_keys: set[str] = set()

    for idx, company_id in enumerate(company_ids):
        company = session.get(Company, company_id)
        if not company:
            continue
        domain = company.normalized_domain or normalize_domain(company.website)
        if not domain:
            log_job(session, job_id, f"No domain for {company.name}", "warn")
            continue

        log_job(session, job_id, f"Processing {company.name} ({domain})")
        public_people: list[DiscoveredPerson] = []

        if use_public:
            try:
                public_people = discover_public_contacts(
                    company.website or f"https://{domain}", fetcher, target_roles
                )
            except Exception as exc:
                log_job(session, job_id, f"Public crawl error: {exc}", "warn")

        processed_keys: set[str] = set()
        for base in public_people:
            base.audit = {**(base.audit or {}), "job_id": job_id}
            norm = normalize_role(base.job_title)
            if not role_matches_targets(norm, target_roles):
                continue
            pk = make_person_key(company_id, base.first_name, base.last_name) or f"anon:{id(base)}"
            if pk in processed_keys:
                continue
            processed_keys.add(pk)

            email_candidates = _collect_candidates_for_person(
                session, base=base, company=company, domain=domain, hunter=hunter, force_refresh=force_refresh
            )
            for c in email_candidates:
                if c.person.email:
                    ek = f"{company_id}:{c.person.email.lower()}"
                    if ek in seen_email_keys:
                        continue
                    seen_email_keys.add(ek)
            _persist_email_candidates(
                session,
                job,
                company,
                make_person_key(company_id, base.first_name, base.last_name),
                email_candidates,
                verify=verify,
                verifier=verifier,
                force_refresh=force_refresh,
            )

        if hunter and use_domain_search and not recent_domain_search_done(session, domain, force_refresh):
            try:
                for person in hunter.domain_search(domain, limit=10):
                    norm = normalize_role(person.job_title)
                    if not role_matches_targets(norm, target_roles) or not person.email:
                        continue
                    ek = f"{company_id}:{person.email.lower()}"
                    if ek in seen_email_keys:
                        continue
                    seen_email_keys.add(ek)
                    ec = EmailCandidate(
                        person,
                        email_finder_called=False,
                        discovery_outcome="new",
                        methods_used=["hunter_domain_search"],
                    )
                    _persist_email_candidates(
                        session,
                        job,
                        company,
                        make_person_key(company_id, person.first_name, person.last_name),
                        [ec],
                        verify=verify,
                        verifier=verifier,
                        force_refresh=force_refresh,
                    )
                log_api_call(
                    session,
                    company_id=company_id,
                    provider="hunter",
                    operation="domain_search",
                    domain=domain,
                    success=True,
                )
            except HunterApiError as exc:
                log_api_call(
                    session,
                    company_id=company_id,
                    provider="hunter",
                    operation="domain_search",
                    domain=domain,
                    success=False,
                    error_type=exc.error_type,
                    error_message=exc.message,
                )
                log_job(session, job_id, f"Domain search skipped: {exc.message}", "warn")

        job.progress_percent = int(((idx + 1) / total) * 100)
        session.commit()

    job.status = DiscoveryJobStatus.COMPLETED.value
    job.finished_at = datetime.now(timezone.utc)
    job.results_count = (
        session.scalar(select(func.count(ContactDiscoveryResult.id)).where(ContactDiscoveryResult.job_id == job.id))
        or 0
    )
    job.progress_message = f"Completed with {job.results_count} email findings"
    session.commit()
    fetcher.close()


def re_enrich_result(session: Session, result_id: int, *, force_refresh: bool = True) -> ContactDiscoveryResult | None:
    row = session.get(ContactDiscoveryResult, result_id)
    if not row or not row.first_name or not row.last_name:
        return None
    company = session.get(Company, row.company_id)
    if not company:
        return None
    domain = company.normalized_domain or normalize_domain(company.website)
    if not domain:
        return None
    hunter = get_hunter_provider(session)
    verifier = get_verifier_provider(session)
    base = DiscoveredPerson(
        first_name=row.first_name,
        last_name=row.last_name,
        full_name=f"{row.first_name} {row.last_name}",
        job_title=row.job_title,
        email=row.email,
        linkedin_url=row.linkedin_url,
        source_url=row.source_url,
        discovery_provider="public_website",
        discovery_method="public_website",
        email_status=row.email_status,
        audit={"job_id": row.job_id, "re_enrich": True},
    )
    person_key = make_person_key(row.company_id, row.first_name, row.last_name) or ""
    hit = _try_email_finder(
        session,
        hunter=hunter,
        domain=domain,
        first_name=row.first_name,
        last_name=row.last_name,
        person_key=person_key,
        company_id=row.company_id,
        force_refresh=force_refresh,
        base_person=base,
    )
    if not hit or not hit.person.email:
        return row
    _apply_verification(session, hit.person, verify=True, verifier=verifier, force_refresh=force_refresh, company_id=row.company_id)
    row.email = hit.person.email.lower()
    row.discovery_method = hit.person.discovery_method
    row.discovery_provider = hit.person.discovery_provider
    row.email_finder_called = hit.email_finder_called
    row.discovery_outcome = hit.discovery_outcome
    row.verification_status = hit.person.verification_status
    row.verification_score = hit.person.verification_score
    row.verified_at = datetime.now(timezone.utc) if hit.person.verification_status else None
    row.methods_used = json.dumps(hit.methods_used)
    norm = normalize_role(row.job_title)
    row.priority_score, row.priority_explanation = compute_priority_score(
        normalized_role=norm,
        email_status=row.email_status,
        verification_status=row.verification_status,
        discovery_method=row.discovery_method,
        email=row.email,
        job_title=row.job_title,
        company_size=company.company_size,
    )
    session.commit()
    return row


def set_preferred_email(session: Session, result_id: int) -> None:
    row = session.get(ContactDiscoveryResult, result_id)
    if not row or not row.person_key:
        return
    siblings = session.execute(
        select(ContactDiscoveryResult).where(
            ContactDiscoveryResult.job_id == row.job_id,
            ContactDiscoveryResult.person_key == row.person_key,
        )
    ).scalars().all()
    for s in siblings:
        s.is_preferred_email = s.id == result_id
    session.commit()


# import_results_to_crm stays below


def import_results_to_crm(session: Session, result_ids: list[int]) -> dict[str, int]:
    from app.models.enrichment import ContactEmail, EmailVerificationHistory

    imported = 0
    skipped = 0
    rows = session.execute(
        select(ContactDiscoveryResult).where(ContactDiscoveryResult.id.in_(result_ids))
    ).scalars().all()
    for row in rows:
        if row.import_status == "imported":
            skipped += 1
            continue
        if not row.email:
            skipped += 1
            continue

        contact = None
        if row.contact_id:
            contact = session.get(Contact, row.contact_id)
        if not contact:
            contact = session.execute(
                select(Contact).where(Contact.company_id == row.company_id, Contact.email == row.email)
            ).scalar_one_or_none()
        if not contact:
            contact = Contact(
                company_id=row.company_id,
                first_name=row.first_name,
                last_name=row.last_name,
                job_title=row.job_title,
                normalized_role=row.normalized_role,
                email=row.email if row.is_preferred_email else None,
                email_source=row.discovery_provider,
                email_status=row.email_status,
                linkedin_url=row.linkedin_url,
                priority_score=row.priority_score,
                priority_explanation=row.priority_explanation,
                last_verification_date=row.verified_at,
            )
            session.add(contact)
            session.flush()
            imported += 1
        elif not contact.manual_lock:
            if not contact.first_name and row.first_name:
                contact.first_name = row.first_name
            if not contact.last_name and row.last_name:
                contact.last_name = row.last_name
            if not contact.job_title and row.job_title:
                contact.job_title = row.job_title
            if not contact.normalized_role and row.normalized_role:
                contact.normalized_role = row.normalized_role
            if row.is_preferred_email and not contact.email:
                contact.email = row.email
            skipped += 1
        else:
            skipped += 1

        ce = session.execute(select(ContactEmail).where(ContactEmail.email == row.email)).scalar_one_or_none()
        if not ce:
            ce = ContactEmail(
                contact_id=contact.id,
                email=row.email,
                email_status=row.email_status,
                discovery_provider=row.discovery_provider,
                discovery_method=row.discovery_method,
                source_url=row.source_url,
                discovered_at=row.discovered_at,
                verification_provider=row.verification_provider,
                verification_status=row.verification_status,
                verification_score=row.verification_score,
                last_verification_date=row.verified_at,
                is_primary=row.is_preferred_email,
                audit_json=row.audit_json,
            )
            session.add(ce)
        elif row.is_preferred_email:
            ce.is_primary = True

        row.contact_id = contact.id
        row.import_status = "imported"
    session.commit()
    return {"imported": imported, "linked_existing": skipped}
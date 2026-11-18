from __future__ import annotations

import hashlib
import re

from app.people_search.types import ProviderPersonHit, UnifiedPersonCandidate


def normalize_linkedin(url: str | None) -> str | None:
    if not url:
        return None
    u = url.strip().lower().rstrip("/")
    u = re.sub(r"^https?://", "", u)
    u = u.removeprefix("www.")
    u = re.sub(r"^linkedin\.com/(in|pub)/", "", u)
    u = u.split("?")[0].split("#")[0].rstrip("/")
    return u or None


def normalize_domain(domain: str | None) -> str | None:
    if not domain:
        return None
    d = domain.strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = d.split("/")[0].removeprefix("www.")
    return d or None


def make_unified_person_key(hit: ProviderPersonHit) -> str:
    """Conservative keys — never merge on name+company alone."""
    li = normalize_linkedin(hit.linkedin_url)
    if li:
        return f"li:{li}"
    if hit.email:
        return f"em:{hit.email.strip().lower()}"
    pid = (hit.provider_person_id or "").strip()
    if pid:
        return f"pid:{hit.provider}:{pid}"
    raw = "|".join(
        [
            hit.provider,
            hit.first_name or "",
            hit.last_name or "",
            hit.full_name or "",
            hit.job_title or "",
            normalize_domain(hit.company_domain) or "",
            hit.company_name or "",
        ]
    )
    return "uniq:" + hashlib.sha256(raw.encode()).hexdigest()[:24]


def merge_hits(hits: list[ProviderPersonHit]) -> list[UnifiedPersonCandidate]:
    by_key: dict[str, UnifiedPersonCandidate] = {}
    for hit in hits:
        key = make_unified_person_key(hit)
        existing = by_key.get(key)
        rec = {
            "provider": hit.provider,
            "provider_person_id": hit.provider_person_id,
            "source_url": hit.source_url,
        }
        if not existing:
            by_key[key] = UnifiedPersonCandidate(
                person_key=key,
                first_name=hit.first_name,
                last_name=hit.last_name,
                full_name=hit.full_name,
                job_title=hit.job_title,
                company_name=hit.company_name,
                company_domain=normalize_domain(hit.company_domain),
                country=hit.country,
                linkedin_url=hit.linkedin_url,
                email=hit.email.lower() if hit.email else None,
                email_status=hit.email_status or "not_found",
                email_verification_status=hit.email_verification_status,
                providers=[hit.provider],
                provider_records=[rec],
            )
            continue
        if hit.provider not in existing.providers:
            existing.providers.append(hit.provider)
        existing.provider_records.append(rec)
        if not existing.linkedin_url and hit.linkedin_url:
            existing.linkedin_url = hit.linkedin_url
        if not existing.job_title and hit.job_title:
            existing.job_title = hit.job_title
        if not existing.company_domain and hit.company_domain:
            existing.company_domain = normalize_domain(hit.company_domain)
        if not existing.company_name and hit.company_name:
            existing.company_name = hit.company_name
        if not existing.country and hit.country:
            existing.country = hit.country
        if hit.email:
            if not existing.email:
                existing.email = hit.email.lower()
                existing.email_status = hit.email_status or "unknown"
                existing.email_verification_status = hit.email_verification_status
            elif existing.email.lower() != hit.email.lower():
                existing.provider_records.append(
                    {"alternate_email": hit.email.lower(), "provider": hit.provider, "status": hit.email_status}
                )
    return list(by_key.values())

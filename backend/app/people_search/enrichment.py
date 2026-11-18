from __future__ import annotations

from app.people_search.base import PeopleDataProvider
from app.people_search.credits import estimate_enrichment_cost
from app.people_search.dedupe import normalize_domain
from app.people_search.email_status import normalize_email_status
from app.people_search.types import EmailHit, ProviderPersonHit, UnifiedPersonCandidate

# Prefer people-database enrichers before Hunter Email Finder.
ENRICHMENT_PROVIDER_ORDER = ("prospeo", "apollo", "snov", "hunter")


def _ordered_enrichment_providers(provider_ids: list[str]) -> list[str]:
    rank = {p: i for i, p in enumerate(ENRICHMENT_PROVIDER_ORDER)}
    return sorted(provider_ids, key=lambda pid: rank.get(pid, 99))


def person_hit_from_unified(person: UnifiedPersonCandidate) -> ProviderPersonHit:
    if person.provider_records:
        primary = person.provider_records[0].get("provider") or "prospeo"
    elif person.providers:
        primary = person.providers[0]
    else:
        primary = "prospeo"
    return ProviderPersonHit(
        provider=primary,
        provider_person_id=(person.provider_records[0].get("provider_person_id") if person.provider_records else None),
        first_name=person.first_name,
        last_name=person.last_name,
        full_name=person.full_name,
        job_title=person.job_title,
        company_name=person.company_name,
        company_domain=person.company_domain,
        country=person.country,
        linkedin_url=person.linkedin_url,
        email=person.email,
        email_status=person.email_status,
    )


def enrich_people_confirmed(
    people: list[UnifiedPersonCandidate],
    providers: list[PeopleDataProvider],
    *,
    provider_ids: list[str],
    verify_emails: bool = True,
    max_records: int = 25,
) -> tuple[list[UnifiedPersonCandidate], dict[str, float], list[str]]:
    """Credit-consuming enrichment — call only after explicit user confirmation."""
    credits_used: dict[str, float] = {p: 0.0 for p in provider_ids}
    credits_used["total"] = 0.0
    errors: list[str] = []
    provider_map = {p.provider_id: p for p in providers}
    updated: list[UnifiedPersonCandidate] = []

    ordered_ids = _ordered_enrichment_providers(provider_ids)

    for person in people[:max_records]:
        domain = normalize_domain(person.company_domain) or ""
        enriched_email = person.email
        enriched_status = person.email_status
        verification = person.email_verification_status

        for pid in ordered_ids:
            provider = provider_map.get(pid)
            if not provider:
                continue
            if enriched_email and enriched_status in ("valid", "verified"):
                break
            hit = person_hit_from_unified(person)
            if pid in ("apollo", "prospeo", "snov") and provider.capabilities.enrich_person:
                res = provider.enrich_person(hit)
            elif provider.capabilities.find_email and domain and hit.first_name and hit.last_name:
                res = provider.find_email(hit, domain)
            else:
                continue
            if not res.ok:
                errors.append(f"{pid}: {res.message}")
                continue
            credits_used[pid] = credits_used.get(pid, 0.0) + float(res.credits_used or 0.0)
            if res.data is None:
                continue
            if isinstance(res.data, EmailHit):
                enriched_email = res.data.email
                enriched_status = res.data.email_status
                verification = res.data.verification_status
            elif isinstance(res.data, ProviderPersonHit):
                if res.data.email:
                    enriched_email = res.data.email
                    enriched_status = res.data.email_status
                    verification = res.data.email_verification_status

        if verify_emails and enriched_email:
            for pid in ordered_ids:
                provider = provider_map.get(pid)
                if not provider or not provider.capabilities.verify_email:
                    continue
                vres = provider.verify_email(enriched_email)
                if vres.ok and vres.data:
                    verification = vres.data.status
                    enriched_status = normalize_email_status(vres.data.status, has_email=True)
                    credits_used[pid] = credits_used.get(pid, 0.0) + float(vres.credits_used or 0.0)
                    break

        person.email = enriched_email
        person.email_status = enriched_status or "not_found"
        person.email_verification_status = verification
        person.enrichment_status = "enriched" if enriched_email else "no_email_found"
        updated.append(person)

    credits_used["total"] = round(sum(v for k, v in credits_used.items() if k != "total"), 2)
    return updated, credits_used, errors


def estimate_for_people(people: list[UnifiedPersonCandidate], provider_ids: list[str]) -> dict[str, float]:
    return estimate_enrichment_cost(people, providers=provider_ids)

from __future__ import annotations

from app.people_search.types import UnifiedPersonCandidate

# Conservative per-operation estimates (not provider-reported balances).
CREDIT_ESTIMATES: dict[str, dict[str, float]] = {
    "apollo": {"enrich_person": 1.0, "find_email": 1.0, "verify_email": 0.0},
    "prospeo": {"enrich_person": 1.0, "find_email": 1.0, "verify_email": 0.0},
    "hunter": {"find_email": 1.0, "verify_email": 0.5},
    "snov": {"enrich_person": 1.0, "find_email": 1.0, "verify_email": 0.5},
}

# Apollo people/match can reach 9 credits with phone/waterfall; we surface a range in UI via notes.
APOLLO_ENRICH_MAX_ESTIMATE = 9.0


def estimate_enrichment_cost(
    people: list[UnifiedPersonCandidate],
    *,
    providers: list[str],
    include_verification: bool = True,
) -> dict[str, float | str]:
    totals: dict[str, float | str] = {p: 0.0 for p in providers}
    for person in people:
        for provider in providers:
            if provider not in person.providers and provider != "hunter":
                continue
            if person.email and person.email_status in ("valid", "verified"):
                continue
            if provider in ("apollo", "prospeo", "snov"):
                totals[provider] = float(totals[provider]) + CREDIT_ESTIMATES[provider]["enrich_person"]
            elif provider == "hunter":
                if person.first_name and person.last_name and person.company_domain:
                    totals[provider] = float(totals[provider]) + CREDIT_ESTIMATES["hunter"]["find_email"]
            if include_verification and provider in ("hunter", "prospeo", "snov"):
                totals[provider] = float(totals[provider]) + CREDIT_ESTIMATES[provider]["verify_email"]
    numeric = {k: v for k, v in totals.items() if isinstance(v, (int, float))}
    totals["total"] = round(sum(numeric.values()), 2)
    totals["estimate_quality"] = "approximate"
    totals["notes"] = (
        "Apollo enrichment is typically 0–1 credits without phone/waterfall; up to 9 possible. "
        "Hunter Email Finder: 1 credit when an email is found. "
        "Prospeo search (separate from enrich) costs 1 credit per page with results."
    )
    return totals

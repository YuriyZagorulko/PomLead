from __future__ import annotations

from app.core.enums import NormalizedRole
from app.people_search.role_titles import person_titles_for_apollo
from app.people_search.types import PersonSearchCriteria

# Prospeo seniority values (free-tier basic filters — see prospeo.io/api-docs/filters-documentation).
ROLE_TO_PROSPEO_SENIORITY: dict[str, str] = {
    NormalizedRole.FOUNDER.value: "Founder/Owner",
    NormalizedRole.CO_FOUNDER.value: "Founder/Owner",
    NormalizedRole.CEO.value: "C-Suite",
    NormalizedRole.CTO.value: "C-Suite",
    NormalizedRole.COO.value: "C-Suite",
    NormalizedRole.CPO.value: "C-Suite",
    NormalizedRole.HEAD_OF_ENGINEERING.value: "VP",
    NormalizedRole.VP_ENGINEERING.value: "VP",
    NormalizedRole.HEAD_OF_PRODUCT.value: "VP",
    NormalizedRole.VP_PRODUCT.value: "VP",
    NormalizedRole.MANAGING_DIRECTOR.value: "Director",
}


def prospeo_filter_warnings(criteria: PersonSearchCriteria, *, free_tier: bool = True) -> list[str]:
    warnings: list[str] = []
    if not free_tier:
        return warnings
    if criteria.technologies:
        warnings.append(
            "Technology filters are not applied on Prospeo Free API (typically Starter+). "
            "Remove technologies or upgrade Prospeo."
        )
    if criteria.company_size_min is not None or criteria.company_size_max is not None:
        warnings.append(
            "Company size / headcount filters are not applied on Prospeo Free API (often PRO+). "
            "Use job title and location filters instead."
        )
    if criteria.industries:
        warnings.append(
            "Industry filters may require a paid Prospeo plan (PLAN_REQUIRED). "
            "Only basic filters are sent on Free tier."
        )
    return warnings


def build_prospeo_filters(criteria: PersonSearchCriteria, *, free_tier: bool = True) -> dict:
    """Build Prospeo `/search-person` filters using Free-safe fields only when free_tier=True."""
    filters: dict = {}
    titles = person_titles_for_apollo(criteria.job_titles)
    if titles:
        filters["person_job_title"] = {"include": titles[:25]}

    seniorities: list[str] = []
    for role in criteria.job_titles:
        s = ROLE_TO_PROSPEO_SENIORITY.get(role)
        if s and s not in seniorities:
            seniorities.append(s)
    if seniorities:
        filters["person_seniority"] = {"include": seniorities}

    if criteria.countries:
        filters["person_location_search"] = {"include": criteria.countries[:25]}

    domain_terms = [d.replace("www.", "").strip() for d in criteria.company_domains if d.strip()]
    search_terms: list[str] = []
    if criteria.query_text and not titles:
        search_terms.append(criteria.query_text[:100])
    search_terms.extend(domain_terms[:10])
    if search_terms:
        filters["person_search"] = {"include": search_terms[:20], "match_mode": "SMART"}

    if not free_tier:
        if criteria.industries:
            filters["company_industry"] = {"include": criteria.industries[:10]}
    return filters

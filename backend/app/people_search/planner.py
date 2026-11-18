from __future__ import annotations

import re

from app.core.enums import DEFAULT_TARGET_ROLES
from app.people_search.types import PersonSearchCriteria

_COUNTRY_ALIASES = {
    "us": "United States",
    "usa": "United States",
    "uk": "United Kingdom",
    "u.k.": "United Kingdom",
    "de": "Germany",
    "nl": "Netherlands",
    "ch": "Switzerland",
    "dk": "Denmark",
}

_ROLE_KEYWORDS = {
    "founder": "founder",
    "co-founder": "co_founder",
    "ceo": "ceo",
    "cto": "cto",
    "coo": "coo",
    "cpo": "cpo",
    "vp engineering": "vp_engineering",
    "head of engineering": "head_engineering",
    "vp product": "vp_product",
    "head of product": "head_product",
}


def plan_criteria_from_description(
    query_text: str,
    *,
    target_roles: list[str] | None = None,
    countries: list[str] | None = None,
    industries: list[str] | None = None,
    company_domains: list[str] | None = None,
    company_size_min: int | None = None,
    company_size_max: int | None = None,
    technologies: list[str] | None = None,
    per_page: int = 25,
) -> PersonSearchCriteria:
    text = (query_text or "").lower()
    roles = list(target_roles or [])
    if not roles:
        for phrase, role in _ROLE_KEYWORDS.items():
            if phrase in text and role not in roles:
                roles.append(role)
        if not roles:
            roles = [r.value for r in DEFAULT_TARGET_ROLES[:6]]

    parsed_countries = list(countries or [])
    if not parsed_countries:
        for token in re.findall(r"\b[a-z]{2,}\b", text):
            if token in _COUNTRY_ALIASES:
                parsed_countries.append(_COUNTRY_ALIASES[token])
        for name in (
            "united states",
            "united kingdom",
            "germany",
            "netherlands",
            "switzerland",
            "denmark",
        ):
            if name in text:
                label = name.title() if name != "united states" else "United States"
                if name == "united kingdom":
                    label = "United Kingdom"
                if label not in parsed_countries:
                    parsed_countries.append(label)

    parsed_industries = list(industries or [])
    if not parsed_industries:
        if "saas" in text or "b2b" in text:
            parsed_industries.append("saas")
        if "ai" in text or "artificial intelligence" in text:
            parsed_industries.append("artificial intelligence")

    return PersonSearchCriteria(
        query_text=query_text,
        job_titles=roles,
        countries=parsed_countries,
        industries=parsed_industries,
        company_domains=list(company_domains or []),
        company_size_min=company_size_min,
        company_size_max=company_size_max,
        technologies=list(technologies or []),
        per_page=per_page,
    )

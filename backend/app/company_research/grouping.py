from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from app.core.domain import normalize_domain


def normalize_company_name(name: str | None) -> str:
    if not name:
        return ""
    s = name.strip().lower()
    s = re.sub(r"\b(inc|llc|ltd|limited|gmbh|ag|sa|srl|bv|oy|ab|as|plc|corp|corporation|co)\b\.?", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def make_company_research_key(
    *,
    company_name: str | None,
    company_domain: str | None,
    country: str | None = None,
) -> str:
    domain = normalize_domain(company_domain or "")
    if domain:
        return f"dom:{domain}"
    norm = normalize_company_name(company_name)
    if norm:
        country_part = (country or "").strip().lower()[:2]
        digest = hashlib.sha256(f"{norm}|{country_part}".encode()).hexdigest()[:20]
        return f"name:{digest}"
    return f"unknown:{hashlib.sha256(b'').hexdigest()[:12]}"


@dataclass
class GroupedCompany:
    company_key: str
    original_name: str | None
    normalized_name: str
    company_domain: str | None
    country: str | None
    linkedin_reference_url: str | None
    person_result_ids: list[int] = field(default_factory=list)


def group_people_results(rows: list) -> list[GroupedCompany]:
    """Group PeopleSearchResult rows by unique company key."""
    buckets: dict[str, GroupedCompany] = {}
    for row in rows:
        key = make_company_research_key(
            company_name=row.company_name,
            company_domain=row.company_domain,
            country=row.country,
        )
        if key not in buckets:
            buckets[key] = GroupedCompany(
                company_key=key,
                original_name=row.company_name,
                normalized_name=normalize_company_name(row.company_name),
                company_domain=normalize_domain(row.company_domain) if row.company_domain else None,
                country=row.country,
                linkedin_reference_url=None,
            )
        g = buckets[key]
        g.person_result_ids.append(row.id)
        if not g.original_name and row.company_name:
            g.original_name = row.company_name
        if not g.company_domain and row.company_domain:
            g.company_domain = normalize_domain(row.company_domain)
        if not g.country and row.country:
            g.country = row.country
        if row.linkedin_url and not g.linkedin_reference_url:
            if "linkedin.com/company" in row.linkedin_url.lower():
                g.linkedin_reference_url = row.linkedin_url
    return list(buckets.values())

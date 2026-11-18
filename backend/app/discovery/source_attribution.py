from __future__ import annotations

from urllib.parse import urlparse

from app.core.domain import normalize_domain

# Page titles mistaken for agency names during crawl
_NOISE_AGENCY_NAMES = frozenset(
    {
        "all clients",
        "portfolio of working case studies",
        "technology and business transformation case studies",
        "clients",
        "case studies",
        "our work",
        "customer stories",
    }
)

_KNOWN_AGENCY_BY_DOMAIN: dict[str, str] = {
    "ciklum.com": "Ciklum",
    "www.ciklum.com": "Ciklum",
    "netguru.com": "Netguru",
    "www.netguru.com": "Netguru",
    "softeq.com": "Softeq",
    "www.softeq.com": "Softeq",
}


def agency_domain_from_url(url: str | None) -> str | None:
    if not url:
        return None
    return normalize_domain(url)


def discovery_source_label(*, agency_name: str | None, case_study_url: str | None) -> str:
    """Human-readable attribution: which agency portfolio supplied this client lead."""
    dom = agency_domain_from_url(case_study_url)
    if dom:
        base = dom.removeprefix("www.")
        if base in _KNOWN_AGENCY_BY_DOMAIN or dom in _KNOWN_AGENCY_BY_DOMAIN:
            return _KNOWN_AGENCY_BY_DOMAIN.get(base) or _KNOWN_AGENCY_BY_DOMAIN.get(dom) or base
    if agency_name:
        low = agency_name.strip().lower()
        if low and low not in _NOISE_AGENCY_NAMES and len(low) < 80:
            return agency_name.strip()
    if dom:
        return dom
    return agency_name or "Agency case study"


def is_target_company_import_row(
    *,
    customer_name: str | None,
    customer_domain: str | None,
    case_study_url: str | None,
    agency_name: str | None,
    qualification_status: str | None,
    relationship_confirmed: bool | None,
) -> bool:
    """True when row represents an end-customer company safe to import to CRM."""
    if not customer_name or not customer_name.strip():
        return False
    if qualification_status != "confirmed":
        return False
    if relationship_confirmed is False:
        return False
    name_low = customer_name.strip().lower()
    if name_low in _NOISE_AGENCY_NAMES:
        return False
    agency_dom = agency_domain_from_url(case_study_url)
    cust_dom = customer_domain or normalize_domain(customer_name)
    if agency_dom and cust_dom and agency_dom == cust_dom:
        return False
    source_label = discovery_source_label(agency_name=agency_name, case_study_url=case_study_url)
    if source_label.lower() == name_low:
        return False
    if agency_name and agency_name.strip().lower() == name_low:
        return False
    return True

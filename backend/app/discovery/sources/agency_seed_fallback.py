"""Public agency portfolio entry points verified from Docker (robots + HTTP 200)."""

from __future__ import annotations

import re

from app.core.domain import normalize_domain

# Ukrainian / regional IT services firms — portfolio pages reachable from pomlead-backend container.
_UKRAINE_AGENCY_PORTFOLIOS: tuple[str, ...] = (
    "https://www.ciklum.com/case-studies/",
    "https://www.softeq.com/portfolio",
)

# Additional agencies (broader region) for client case study extraction when UA-focused search runs.
_SUPPLEMENTAL_AGENCY_PORTFOLIOS: tuple[str, ...] = (
    "https://www.netguru.com/clients",
)


def fallback_agency_portfolio_urls(description: str, *, max_urls: int = 8) -> list[str]:
    """Return crawl seeds from known public agency portfolios matching description geography."""
    text = description.lower()
    urls: list[str] = []
    if re.search(r"ukrain|украин|україн", text):
        urls.extend(_UKRAINE_AGENCY_PORTFOLIOS)
        urls.extend(_SUPPLEMENTAL_AGENCY_PORTFOLIOS[:1])
    seen: set[str] = set()
    out: list[str] = []
    for url in urls:
        dom = normalize_domain(url)
        if not dom or dom in seen:
            continue
        seen.add(dom)
        out.append(url)
        if len(out) >= max_urls:
            break
    return out

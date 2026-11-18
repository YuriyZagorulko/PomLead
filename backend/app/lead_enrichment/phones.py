from __future__ import annotations

import re

from bs4 import BeautifulSoup

from app.core.domain import normalize_domain
from app.discovery.crawl.fetcher import HttpFetcher

PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{2,4}[\s.-]?\d{2,4}[\s.-]?\d{2,9}(?!\d)"
)


def discover_public_phones(company_website: str, fetcher: HttpFetcher) -> list[dict]:
    domain = normalize_domain(company_website)
    if not domain:
        return []
    base = company_website if company_website.startswith("http") else f"https://{domain}"
    paths = ("/contact", "/contact-us", "/about", "/imprint", "/legal")
    seen: set[str] = set()
    out: list[dict] = []

    for path in paths:
        url = base.rstrip("/") + path
        st, html, err = fetcher.fetch(url)
        if err or not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        for tag in soup.find_all(["footer", "nav", "header"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
        for match in PHONE_RE.finditer(text):
            raw = match.group(0).strip()
            digits = re.sub(r"\D", "", raw)
            if len(digits) < 8 or len(digits) > 15:
                continue
            if raw in seen:
                continue
            seen.add(raw)
            out.append(
                {
                    "number": raw,
                    "type": "company",
                    "source_url": url,
                    "confidence": "medium",
                    "verification_status": "unknown",
                }
            )
            if len(out) >= 3:
                return out
    return out

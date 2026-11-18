from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.core.domain import normalize_domain
from app.discovery.extraction.client_qualification import extract_qualified_clients, _is_portfolio_index_url
from app.discovery.types import ExtractedCaseStudy, ExtractedCustomer

CASE_STUDY_PATH_HINTS = (
    "case-stud",
    "case_stud",
    "portfolio",
    "our-work",
    "projects",
    "clients",
    "customer-stories",
    "success-stories",
    "testimonial",
)


def find_case_study_links(base_url: str, html: str, limit: int = 50) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    base_host = normalize_domain(base_url)
    found: list[str] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full = urljoin(base_url, href)
        parsed = urlparse(full)
        if parsed.scheme not in ("http", "https"):
            continue
        path_lower = (parsed.path or "").lower()
        text_lower = (a.get_text(" ", strip=True) or "").lower()
        if not any(h in path_lower or h in text_lower for h in CASE_STUDY_PATH_HINTS):
            continue
        if _is_shallow_listing_link(full):
            continue
        host = normalize_domain(full)
        if base_host and host and host != base_host:
            continue
        if full in seen:
            continue
        seen.add(full)
        found.append(full)
        if len(found) >= limit:
            break
    return found


def _is_shallow_listing_link(url: str) -> bool:
    if _is_portfolio_index_url(url):
        return True
    path = urlparse(url).path.rstrip("/").lower()
    if "/testimonials" in path and path.endswith("/testimonials"):
        return True
    if path.endswith("/featured_projects") or path.endswith("/featured-projects"):
        return True
    if re.search(r"/clients/?$", path):
        return True
    return False


def extract_agency_name(base_url: str, html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
        if title:
            return title.split("|")[0].split("-")[0].strip()[:512]
    host = normalize_domain(base_url) or base_url
    return host


def parse_case_study_page(
    *,
    page_url: str,
    html: str,
    agency_name: str,
    agency_website: str | None,
    source_type: str,
) -> ExtractedCaseStudy | None:
    soup = BeautifulSoup(html, "lxml")
    title_tag = soup.find("h1")
    title = title_tag.get_text(" ", strip=True) if title_tag else None
    if not title:
        og = soup.find("meta", property="og:title")
        if og and og.get("content"):
            title = og["content"].strip()

    published_at = _parse_published_date(soup)
    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p") if p.get_text(strip=True)]
    description = "\n".join(paragraphs[:6])[:4000] if paragraphs else None
    excerpt = paragraphs[0][:500] if paragraphs else None

    qualified = extract_qualified_clients(
        page_url=page_url,
        html=html,
        agency_name=agency_name,
        agency_website=agency_website,
        case_title=title,
    )
    customers = [
        ExtractedCustomer(
            customer_name=c.name,
            customer_website=c.website,
            normalized_domain=c.normalized_domain,
            source_excerpt=c.evidence_text[:500],
            evidence_type=c.evidence_type,
            evidence_text=c.evidence_text,
            extraction_confidence=c.confidence,
            relationship_confirmed=c.relationship_confirmed,
            qualification_status=c.qualification_status,
            entity_kind=c.entity_kind,
        )
        for c in qualified
    ]

    if not customers:
        return None

    return ExtractedCaseStudy(
        url=page_url,
        title=title,
        agency_name=agency_name,
        agency_website=agency_website,
        project_description=description,
        source_excerpt=excerpt,
        published_at=published_at,
        customers=customers,
        source_type=source_type,
    )


def _parse_published_date(soup: BeautifulSoup) -> datetime | None:
    for sel, attr in (
        ("meta[property='article:published_time']", "content"),
        ("meta[name='pubdate']", "content"),
        ("time[datetime]", "datetime"),
    ):
        tag = soup.select_one(sel)
        if tag and tag.get(attr):
            raw = tag[attr].strip()
            for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d", "%Y/%m/%d"):
                try:
                    dt = datetime.strptime(raw[:19], fmt.replace("%z", ""))
                    return dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
    return None


def _is_noise_customer_name(name: str) -> bool:
    from app.discovery.extraction.client_qualification import CUSTOMER_NAME_BLOCKLIST

    low = name.lower().strip()
    if len(low) < 2 or low in CUSTOMER_NAME_BLOCKLIST:
        return True
    if "submenu" in low or low.startswith("s "):
        return True
    if len(name) > 120:
        return True
    return False

"""Turn tool output into cited facts. Page text is data, not instructions."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from app.core.crm_validation import parse_email
from app.core.domain import normalize_domain
from app.email_enrichment.roles import normalize_role, role_matches_targets

MAILTO_RE = re.compile(r"mailto:([^\"'\s>?]+)", re.I)
EMAIL_RE = re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I)
LINKEDIN_RE = re.compile(r"https?://(?:[\w.]+\.)?linkedin\.com/(?:company|in)/[A-Za-z0-9_\-%/]+", re.I)
PERSON_RE = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b[^A-Za-z]{0,12}\b(Founder|Co-Founder|CEO|Chief Executive Officer|CTO|Chief Technology Officer|Managing Director|VP Engineering|Head of Engineering|Head of Product)\b",
)


@dataclass(frozen=True)
class CitedFact:
    field_name: str
    value_text: str
    source: str
    source_url: str
    confidence: str
    evidence: str
    tool_name: str
    owner_kind: str = "company"


def extract_public_page(html: str, page_url: str, *, source: str = "public website") -> list[CitedFact]:
    facts: list[CitedFact] = []
    domain = normalize_domain(page_url)
    if page_url.startswith(("http://", "https://")):
        facts.append(CitedFact("website", page_url.split("#")[0], source, page_url, "probable", "Fetched page", "public_website"))
    if domain:
        facts.append(CitedFact("normalized_domain", domain, source, page_url, "high", f"Host of {page_url}", "public_website"))
    emails: set[str] = set()
    for match in MAILTO_RE.findall(html or ""):
        emails.add(match.split("?")[0])
    for match in EMAIL_RE.findall(html or ""):
        emails.add(match)
    for address in sorted(emails):
        try:
            parsed = parse_email(address)
        except ValueError:
            continue
        if parsed:
            facts.append(CitedFact("general_email", parsed, source, page_url, "probable", "Address published on the page", "public_website"))
    for url in dict.fromkeys(LINKEDIN_RE.findall(html or "")):
        field = "linkedin_url" if "/company/" in url.lower() else "person_linkedin"
        facts.append(CitedFact(field, url.split("?")[0], source, page_url, "probable", "LinkedIn link on the page", "public_website"))
    for name, title in PERSON_RE.findall(html or ""):
        role = normalize_role(title)
        if not role_matches_targets(role, []):
            continue
        payload = json.dumps({"full_name": name, "job_title": title}, ensure_ascii=False)
        facts.append(
            CitedFact(
                "proposed_person",
                payload,
                source,
                page_url,
                "low",
                f"{name} listed as {title}",
                "public_website",
            )
        )
    return facts


def keep_cited_model_facts(payload: object, allowed_urls: set[str], *, tool_name: str = "ai_planner") -> list[CitedFact]:
    """Drop any model fact whose URL was not returned by a registered tool."""
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return []
    rows = payload.get("facts") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return []
    kept: list[CitedFact] = []
    allowed = {url.rstrip("/") for url in allowed_urls}
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = str(row.get("source_url") or "").strip()
        field_name = str(row.get("field_name") or "").strip()
        value = str(row.get("value") or "").strip()
        if not url or not field_name or not value or url.rstrip("/") not in allowed:
            continue
        confidence = str(row.get("confidence") or "low").casefold()
        if confidence not in {"low", "probable", "high"}:
            confidence = "low"
        kept.append(
            CitedFact(
                field_name,
                value,
                str(row.get("source") or "AI extraction"),
                url,
                confidence,
                str(row.get("evidence") or "")[:1000],
                tool_name,
            )
        )
    return kept


def map_provider_email_result(status: str | None) -> str:
    text = (status or "").casefold().replace("-", "_").replace(" ", "_")
    if text in {"valid", "deliverable"}:
        return "valid"
    if text in {"invalid", "undeliverable"}:
        return "invalid"
    if text in {"catch_all", "accept_all", "catchall"}:
        return "catch_all"
    if text in {"error", "risky", "unknown", "unverifiable"}:
        return "unknown" if text != "error" else "error"
    return "unknown"

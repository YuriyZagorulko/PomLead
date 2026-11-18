from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.core.search_countries import SEARCH_COUNTRY_BY_ID, SEARCH_COUNTRY_OPTIONS, SearchCountryOption, resolve_country_labels


def infer_country_ids_from_description(description: str) -> list[str]:
    """Detect geography mentioned in natural language (never defaults to Ukraine)."""
    text = description.lower()
    found: list[str] = []
    for opt in SEARCH_COUNTRY_OPTIONS:
        if opt.id == "other":
            continue
        label = opt.label.lower()
        if label in text or opt.id.replace("_", " ") in text:
            found.append(opt.id)
    # Common aliases
    aliases = {
        "uk": "united_kingdom",
        "u.k.": "united_kingdom",
        "usa": "united_states",
        "u.s.": "united_states",
        "u.s.a.": "united_states",
        "україн": "ukraine",
        "украин": "ukraine",
        "romania": "romania",
        "romanian": "romania",
    }
    for token, cid in aliases.items():
        if token in text and cid not in found:
            if cid in SEARCH_COUNTRY_BY_ID:
                found.append(cid)
    return list(dict.fromkeys(found))


def resolve_effective_country_ids(description: str, country_ids: list[str]) -> list[str]:
    if country_ids:
        return country_ids
    inferred = infer_country_ids_from_description(description)
    return inferred


def resolve_agency_query_country_ids(description: str, country_ids: list[str]) -> list[str]:
    """
    Countries used to find agency websites (portfolio/case studies).

    Saved Search `target_countries` often lists end-customer markets (US, EU), not where
    agencies are headquartered. When the description names agency geography, prefer that.
    """
    text = description.lower()
    inferred = infer_country_ids_from_description(description)
    if any(k in text for k in ("agency", "agencies", "агентств", "portfolio", "case stud")):
        if "ukrain" in text and ("agency" in text or "agencies" in text or "based in" in text):
            return ["ukraine"]
        if "based in" in text:
            for cid in inferred:
                opt = SEARCH_COUNTRY_BY_ID.get(cid)
                if opt and f"based in {opt.label.lower()}" in text:
                    return [cid]
                if opt and f"in {opt.label.lower()}" in text and "client" not in text[: text.find(f"in {opt.label.lower()}")]:
                    return [cid]
        if len(inferred) == 1:
            return inferred
    return resolve_effective_country_ids(description, country_ids)


SPECIALTY_TEMPLATES = (
    "custom software development agency portfolio",
    "SaaS development agency case studies",
    "AI development agency our work",
    "MVP development agency clients",
    "web application development agency case study",
)

BLOCKLIST_DOMAINS = (
    "linkedin.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "wikipedia.org",
    "instagram.com",
    "tiktok.com",
    "medium.com",
)


@dataclass
class PlannedQuery:
    text: str
    country_id: str | None = None
    country_label: str | None = None
    brave_country_code: str | None = None
    focus: str = "agency_discovery"

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "country_id": self.country_id,
            "country_label": self.country_label,
            "brave_country_code": self.brave_country_code,
            "focus": self.focus,
        }


@dataclass
class QueryPlanResult:
    queries: list[PlannedQuery] = field(default_factory=list)
    planner: str = "deterministic"
    exclusions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "queries": [q.to_dict() for q in self.queries],
            "planner": self.planner,
            "exclusions": self.exclusions,
            "notes": self.notes,
        }


def _extract_exclusions(description: str) -> list[str]:
    text = description.lower()
    exclusions: list[str] = []
    patterns = [
        r"exclude\s+([^\.;\n]+)",
        r"excluding\s+([^\.;\n]+)",
        r"without\s+([^\.;\n]+)",
        r"не\s+([^\.;\n]+)",
        r"исключ[^\.;\n:]*:?\s*([^\.;\n]+)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            chunk = m.group(1).strip()
            if chunk and len(chunk) < 200:
                exclusions.append(chunk)
    return exclusions[:8]


def _dedupe_queries(queries: list[PlannedQuery], *, limit: int = 16) -> list[PlannedQuery]:
    seen: set[str] = set()
    out: list[PlannedQuery] = []
    for q in queries:
        key = f"{q.brave_country_code or ''}|{q.text.lower().strip()}"
        if key in seen:
            continue
        seen.add(key)
        out.append(q)
        if len(out) >= limit:
            break
    return out


def build_deterministic_plan(
    *,
    description: str,
    country_ids: list[str],
    industry: str | None = None,
    keyword_override: str | None = None,
) -> QueryPlanResult:
    exclusions = _extract_exclusions(description)
    countries = resolve_country_labels(resolve_agency_query_country_ids(description, country_ids))
    if not countries:
        countries = [SearchCountryOption("other", "Other countries", None)]

    queries: list[PlannedQuery] = []
    if keyword_override and keyword_override.strip():
        for c in countries:
            queries.append(
                PlannedQuery(
                    text=f"{keyword_override.strip()} {c.label} software agency",
                    country_id=c.id,
                    country_label=c.label,
                    brave_country_code=c.brave_country_code,
                    focus="keyword_override",
                )
            )

    desc_lower = description.lower()
    extra_terms: list[str] = []
    if industry:
        extra_terms.append(industry.strip())
    for token in ("saas", "ai", "mvp", "fintech", "healthcare", "b2b", "react", "python", "fastapi", "next.js"):
        if token in desc_lower and token not in extra_terms:
            extra_terms.append(token)

    for c in countries:
        for template in SPECIALTY_TEMPLATES:
            parts = [c.label, template]
            if extra_terms:
                parts.insert(1, " ".join(extra_terms[:3]))
            queries.append(
                PlannedQuery(
                    text=" ".join(parts),
                    country_id=c.id,
                    country_label=c.label,
                    brave_country_code=c.brave_country_code,
                    focus="template",
                )
            )

    if description.strip() and len(description) < 220:
        for c in countries[:3]:
            queries.append(
                PlannedQuery(
                    text=f"{c.label} {description.strip()[:160]} software development agency",
                    country_id=c.id,
                    country_label=c.label,
                    brave_country_code=c.brave_country_code,
                    focus="description_snippet",
                )
            )

    notes = [
        "Queries target agency websites (portfolio/case studies), not end-customer companies.",
        "Customer locations mentioned in case studies are not treated as agency locations.",
    ]
    if exclusions:
        notes.append("Exclusion phrases captured for filtering; refine description if too many irrelevant agencies appear.")

    return QueryPlanResult(
        queries=_dedupe_queries(queries),
        planner="deterministic",
        exclusions=exclusions,
        notes=notes,
    )


def try_ai_query_plan(
    session: Session,
    *,
    description: str,
    country_ids: list[str],
    industry: str | None,
    keyword_override: str | None,
) -> QueryPlanResult | None:
    from app.discovery.ai_query_planner import plan_queries_with_active_chat_provider

    return plan_queries_with_active_chat_provider(
        session,
        description=description,
        country_ids=country_ids,
        industry=industry,
        keyword_override=keyword_override,
    )


def plan_search_queries(
    session: Session | None,
    *,
    description: str,
    country_ids: list[str],
    industry: str | None = None,
    keyword_override: str | None = None,
    allow_ai: bool = True,
) -> QueryPlanResult:
    base = build_deterministic_plan(
        description=description,
        country_ids=resolve_effective_country_ids(description, country_ids),
        industry=industry,
        keyword_override=keyword_override,
    )
    if not allow_ai or not session or not description.strip():
        return base

    ai_plan = try_ai_query_plan(
        session,
        description=description,
        country_ids=resolve_effective_country_ids(description, country_ids),
        industry=industry,
        keyword_override=keyword_override,
    )
    if not ai_plan or not ai_plan.queries:
        return base

    merged = _dedupe_queries(ai_plan.queries + base.queries, limit=18)
    return QueryPlanResult(
        queries=merged,
        planner=ai_plan.planner,
        exclusions=list(dict.fromkeys(ai_plan.exclusions + base.exclusions)),
        notes=base.notes + ai_plan.notes,
    )


def planned_queries_from_dicts(items: list[dict]) -> list[PlannedQuery]:
    out: list[PlannedQuery] = []
    for item in items:
        text = (item.get("text") or "").strip()
        if not text:
            continue
        out.append(
            PlannedQuery(
                text=text,
                country_id=item.get("country_id"),
                country_label=item.get("country_label"),
                brave_country_code=item.get("brave_country_code"),
                focus=item.get("focus") or "agency_discovery",
            )
        )
    return out


def url_blocked_by_exclusions(url: str, title: str, snippet: str, exclusions: list[str]) -> bool:
    blob = f"{url} {title} {snippet}".lower()
    for domain in BLOCKLIST_DOMAINS:
        if domain in blob:
            return True
    for ex in exclusions:
        for word in re.split(r"[\s,;/]+", ex.lower()):
            if len(word) > 4 and word in blob:
                return True
    return False

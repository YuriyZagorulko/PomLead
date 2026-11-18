from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.discovery.query_planner import (
    infer_country_ids_from_description,
    resolve_agency_query_country_ids,
    resolve_effective_country_ids,
)


@dataclass
class AgentStrategyPlan:
    strategy_type: str  # agency_case_studies | direct_company | hiring_signals | startup | mixed
    company_types: list[str] = field(default_factory=list)
    pomvix_services: list[str] = field(default_factory=list)
    country_ids: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    search_queries: list[str] = field(default_factory=list)
    target_roles: list[str] = field(default_factory=list)
    relevance_signals: list[str] = field(default_factory=list)
    fallback_sources: list[str] = field(default_factory=list)
    planner: str = "deterministic"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "strategy_type": self.strategy_type,
            "company_types": self.company_types,
            "pomvix_services": self.pomvix_services,
            "country_ids": self.country_ids,
            "sources": self.sources,
            "search_queries": self.search_queries,
            "target_roles": self.target_roles,
            "relevance_signals": self.relevance_signals,
            "fallback_sources": self.fallback_sources,
            "planner": self.planner,
            "notes": self.notes,
        }


def _infer_strategy_type(description: str) -> str:
    d = description.lower()
    if any(k in d for k in ("case stud", "portfolio", "агентств", "agency", "testimonial", "кейс")):
        return "agency_case_studies"
    if any(k in d for k in ("hiring", "vacanc", "cto", "engineer", "наём", "ваканс")):
        return "hiring_signals"
    if any(k in d for k in ("startup", "mvp", "стартап")):
        return "startup"
    if any(k in d for k in ("direct", "компан", "company", "b2b", "saas", "клиент")):
        return "direct_company"
    return "mixed"


def build_deterministic_strategy_plan(
    *,
    description: str,
    country_ids: list[str],
    industry: str | None = None,
) -> AgentStrategyPlan:
    effective = resolve_effective_country_ids(description, country_ids)
    agency_countries = resolve_agency_query_country_ids(description, country_ids)
    st = _infer_strategy_type(description)
    services = [
        "Custom Software Development",
        "AI / LLM Integration",
        "SaaS Development",
        "MVP Development",
        "Web Applications",
        "Backend / API",
        "Business Process Automation",
    ]
    queries: list[str] = []
    query_countries = agency_countries if st in ("agency_case_studies", "mixed") else effective
    for cid in query_countries[:5] or ["other"]:
        label = cid.replace("_", " ")
        if st in ("agency_case_studies", "mixed"):
            queries.append(f"{label} software development agency client case study")
        if st in ("direct_company", "startup", "mixed"):
            for ec in effective[:3] or query_countries[:3]:
                elabel = ec.replace("_", " ")
                queries.append(f"{elabel} B2B SaaS software company")
                queries.append(f"{elabel} fintech platform company")
                break
        if st == "hiring_signals":
            queries.append(f"{label} company hiring CTO software engineer")

    sources = [
        {"id": "public_web_search", "status": "temporarily_unavailable", "role": "primary"},
        {"id": "wikipedia_api", "status": "working", "role": "fallback"},
        {"id": "agency_case_study_crawl", "status": "working", "role": "agency_path"},
        {"id": "public_company_website", "status": "working", "role": "enrichment"},
        {"id": "company_directory", "status": "not_implemented", "role": "optional"},
        {"id": "hunter_enrichment", "status": "not_configured", "role": "optional_enrichment"},
    ]

    return AgentStrategyPlan(
        strategy_type=st,
        company_types=["B2B software buyers", "SaaS operators", "product companies"],
        pomvix_services=services,
        country_ids=effective,
        sources=sources,
        search_queries=queries[:12],
        target_roles=["founder", "co_founder", "ceo", "cto", "coo", "head_of_engineering", "head_of_product"],
        relevance_signals=["product development", "digital transformation", "SaaS", "AI", "MVP"],
        fallback_sources=["wikipedia_api", "agency_portfolio_fallback"],
        planner="deterministic",
        notes=[
            "Deterministic fallback plan — not a substitute for AI when AI provider is configured.",
            f"Inferred geography: {effective or ['global']}",
            f"Agency search geography: {agency_countries or effective}",
        ],
    )


def try_ai_strategy_plan(
    session: Session,
    *,
    description: str,
    country_ids: list[str],
    industry: str | None,
) -> AgentStrategyPlan | None:
    from app.discovery.ai_query_planner import _active_chat_config, _chat_complete
    from app.core.ai_enums import AIProviderKind
    from app.ai.providers.factory import AIProviderFactory

    active = _active_chat_config(session)
    if not active:
        return None
    kind, api_key, model = active
    AIProviderFactory.create(kind, api_key)
    countries = resolve_effective_country_ids(description, country_ids)
    system = (
        "You plan B2B lead discovery for a software services company (Pomvix). "
        "Output ONLY JSON with keys: strategy_type, company_types, pomvix_services, "
        "country_ids (array of ids), sources (array of {id, status, role}), "
        "search_queries (max 10), target_roles, relevance_signals, fallback_sources, notes."
        " Target leads are CUSTOMER companies, not IT agencies (unless using agency case studies as a source)."
    )
    user = f"Search description:\n{description}\n\nCountries hint: {countries}\nIndustry: {industry or 'none'}"
    try:
        raw = _chat_complete(kind, api_key, model, system, user)
    except Exception:
        return None
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return AgentStrategyPlan(
        strategy_type=str(data.get("strategy_type") or "mixed"),
        company_types=list(data.get("company_types") or []),
        pomvix_services=list(data.get("pomvix_services") or []),
        country_ids=list(data.get("country_ids") or countries),
        sources=list(data.get("sources") or []),
        search_queries=list(data.get("search_queries") or [])[:12],
        target_roles=list(data.get("target_roles") or []),
        relevance_signals=list(data.get("relevance_signals") or []),
        fallback_sources=list(data.get("fallback_sources") or ["wikipedia_api"]),
        planner=f"ai:{kind.value}",
        notes=[str(x) for x in (data.get("notes") or [])][:8],
    )


def plan_agent_strategy(
    session: Session | None,
    *,
    description: str,
    country_ids: list[str],
    industry: str | None = None,
    allow_ai: bool = True,
) -> AgentStrategyPlan:
    base = build_deterministic_strategy_plan(
        description=description, country_ids=country_ids, industry=industry
    )
    if not allow_ai or not session or not description.strip():
        return base
    ai = try_ai_strategy_plan(session, description=description, country_ids=country_ids, industry=industry)
    if not ai:
        base.notes.append("AI strategy planner unavailable; using deterministic fallback.")
        return base
    if not ai.search_queries:
        ai.search_queries = base.search_queries
    if not ai.country_ids:
        ai.country_ids = base.country_ids
    ai.notes = ai.notes + base.notes[:1]
    return ai

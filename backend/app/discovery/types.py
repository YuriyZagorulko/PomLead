from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


def normalize_seed_mode(seed_mode: str) -> str:
    if seed_mode in ("brave_and_manual", "web_and_manual", ""):
        return "web_and_manual"
    return seed_mode


@dataclass
class JobConfig:
    search_query: str = ""
    description: str = ""
    target_countries: list[str] = field(default_factory=list)
    source_types: list[str] = field(default_factory=list)
    max_agencies: int = 10
    max_pages: int = 30
    industry: str | None = None
    min_case_study_age_days: int | None = None
    seed_urls: list[str] = field(default_factory=list)
    seed_mode: str = "web_and_manual"  # web_and_manual | manual_only (legacy: brave_and_manual)
    generated_queries: list[dict] = field(default_factory=list)
    query_plan: dict | None = None
    exclusions: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> JobConfig:
        return cls(
            search_query=data.get("search_query") or "",
            description=data.get("description") or data.get("description_nl") or "",
            target_countries=list(data.get("target_countries") or []),
            source_types=list(data.get("source_types") or []),
            max_agencies=int(data.get("max_agencies") or 10),
            max_pages=int(data.get("max_pages") or 30),
            industry=data.get("industry"),
            min_case_study_age_days=data.get("min_case_study_age_days"),
            seed_urls=list(data.get("seed_urls") or []),
            seed_mode=normalize_seed_mode(data.get("seed_mode") or "web_and_manual"),
            generated_queries=list(data.get("generated_queries") or []),
            query_plan=data.get("query_plan"),
            exclusions=list(data.get("exclusions") or []),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "search_query": self.search_query,
            "description": self.description,
            "target_countries": self.target_countries,
            "source_types": self.source_types,
            "max_agencies": self.max_agencies,
            "max_pages": self.max_pages,
            "industry": self.industry,
            "min_case_study_age_days": self.min_case_study_age_days,
            "seed_urls": self.seed_urls,
            "seed_mode": self.seed_mode,
            "generated_queries": self.generated_queries,
            "query_plan": self.query_plan,
            "exclusions": self.exclusions,
        }


@dataclass
class ExtractedCustomer:
    customer_name: str
    customer_website: str | None = None
    normalized_domain: str | None = None
    source_excerpt: str | None = None
    evidence_type: str | None = None
    evidence_text: str | None = None
    extraction_confidence: str | None = None
    relationship_confirmed: bool = False
    qualification_status: str = "confirmed"
    entity_kind: str = "client_company"


@dataclass
class ExtractedCaseStudy:
    url: str
    title: str | None
    agency_name: str
    agency_website: str | None
    project_description: str | None
    source_excerpt: str | None
    published_at: datetime | None
    customers: list[ExtractedCustomer]
    source_type: str


@dataclass
class DiscoveryFinding:
    """Normalized output from any discovery source."""

    source_type: str
    agency_name: str | None
    agency_website: str | None
    customer_name: str
    customer_website: str | None
    customer_domain: str | None
    case_study_url: str | None
    project_description: str | None
    source_excerpt: str | None
    published_at: datetime | None = None
    evidence_type: str | None = None
    evidence_text: str | None = None
    extraction_confidence: str | None = None
    relationship_confirmed: bool = False
    qualification_status: str = "confirmed"
    entity_kind: str = "client_company"

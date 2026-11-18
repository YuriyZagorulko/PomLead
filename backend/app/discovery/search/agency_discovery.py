from __future__ import annotations

from dataclasses import dataclass, field

from app.core.domain import normalize_domain
from app.discovery.query_planner import PlannedQuery, url_blocked_by_exclusions
from app.discovery.search.base import SearchProvider
from app.discovery.search.types import SearchHit

MAX_BRAVE_API_CALLS = 18
RESULTS_PER_CALL = 20


@dataclass
class AgencyUrlDiscoveryResult:
    urls: list[str] = field(default_factory=list)
    hits: list[SearchHit] = field(default_factory=list)
    brave_queries_executed: int = 0
    unique_domains: int = 0
    errors: list[str] = field(default_factory=list)
    configuration_error: str | None = None


def discover_agency_urls(
    provider: SearchProvider,
    planned_queries: list[PlannedQuery],
    *,
    max_agencies: int,
    exclusions: list[str] | None = None,
    max_api_calls: int = MAX_BRAVE_API_CALLS,
) -> AgencyUrlDiscoveryResult:
    exclusions = exclusions or []
    seen_domains: set[str] = set()
    urls: list[str] = []
    hits: list[SearchHit] = []
    api_calls = 0
    errors: list[str] = []

    if not hasattr(provider, "search_hits"):
        return AgencyUrlDiscoveryResult(errors=["Search provider does not support hit-level discovery."])

    search_hits = provider.search_hits  # type: ignore[attr-defined]

    for pq in planned_queries:
        if len(urls) >= max_agencies or api_calls >= max_api_calls:
            break
        offset = 0
        while len(urls) < max_agencies and api_calls < max_api_calls:
            try:
                batch = search_hits(
                    pq.text,
                    count=RESULTS_PER_CALL,
                    country=pq.brave_country_code,
                    offset=offset,
                )
            except Exception as exc:
                errors.append(str(exc)[:200])
                break
            api_calls += 1
            if not batch:
                break
            for hit in batch:
                if url_blocked_by_exclusions(hit.url, hit.title, hit.snippet, exclusions):
                    continue
                domain = normalize_domain(hit.url)
                if not domain or domain in seen_domains:
                    continue
                seen_domains.add(domain)
                urls.append(hit.url)
                hits.append(hit)
                if len(urls) >= max_agencies:
                    break
            if len(batch) < RESULTS_PER_CALL:
                break
            offset += RESULTS_PER_CALL

    return AgencyUrlDiscoveryResult(
        urls=urls,
        hits=hits,
        brave_queries_executed=api_calls,
        unique_domains=len(seen_domains),
        errors=errors,
    )

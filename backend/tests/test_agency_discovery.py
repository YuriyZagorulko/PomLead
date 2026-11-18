from app.discovery.query_planner import PlannedQuery
from app.discovery.search.agency_discovery import discover_agency_urls
from app.discovery.search.types import SearchHit


class FakeProvider:
    def search_hits(self, query, *, count=10, country=None, offset=0):
        if offset > 0:
            return []
        domain = f"agency-{country or 'xx'}.example"
        return [
            SearchHit(
                url=f"https://{domain}/portfolio",
                title="Software agency",
                snippet=query,
                query=query,
                country_code=country,
            )
        ]


def test_discover_dedupes_domains():
    queries = [
        PlannedQuery(text="q1", brave_country_code="DE"),
        PlannedQuery(text="q2", brave_country_code="DE"),
    ]
    result = discover_agency_urls(FakeProvider(), queries, max_agencies=5)
    assert result.brave_queries_executed >= 1
    assert result.unique_domains == 1
    assert len(result.urls) == 1


def test_respects_max_agencies():
    class MultiHitProvider:
        def search_hits(self, query, *, count=10, country=None, offset=0):
            return [
                SearchHit(url=f"https://a{offset}.example", title="x", snippet="", query=query),
                SearchHit(url=f"https://b{offset}.example", title="y", snippet="", query=query),
            ]

    result = discover_agency_urls(
        MultiHitProvider(),
        [PlannedQuery(text="software agency", brave_country_code="US")],
        max_agencies=2,
        max_api_calls=1,
    )
    assert len(result.urls) <= 2

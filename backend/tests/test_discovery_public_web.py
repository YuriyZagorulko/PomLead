"""Public web discovery pipeline tests (mocked HTTP, no live search)."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.discovery.crawl.fetcher import HttpFetcher
from app.discovery.query_planner import infer_country_ids_from_description, resolve_effective_country_ids
from app.discovery.search.public_web import PublicWebSearchProvider
from app.discovery.search.types import SearchHit
from app.models import DiscoveryJob
from app.models.discovery import DiscoveryJobResult

FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"

DDG_SAMPLE_HTML = """
<html><body>
<div class="result">
  <a class="result__a" href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Fagency-de.example%2Fportfolio">Acme Dev Agency</a>
  <div class="result__snippet">Custom software development portfolio</div>
</div>
</body></html>
"""


@pytest.fixture
def db_session():
    import app.models  # noqa: F401

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


class MockWebProvider(PublicWebSearchProvider):
    calls: list[tuple[str, str | None]] = []

    def search_hits(self, query, *, count=10, country=None, offset=0):
        MockWebProvider.calls.append((query, country))
        if offset > 0:
            return []
        cc = (country or "xx").lower()
        return [
            SearchHit(
                url=f"https://agency-{cc}.example/portfolio",
                title="Software agency",
                snippet=query,
                query=query,
                country_code=country,
            )
        ]


def test_infer_countries_from_description_not_default_ukraine():
    assert "ukraine" in infer_country_ids_from_description("Find customers in Ukraine only")
    us = infer_country_ids_from_description("Find SaaS companies in the United States")
    assert "united_states" in us
    assert "ukraine" not in us


def test_resolve_effective_countries_prefers_explicit_selection():
    ids = resolve_effective_country_ids("Ukraine only in text", ["germany"])
    assert ids == ["germany"]


def test_duckduckgo_html_parser(monkeypatch):
    import httpx

    class FakeResp:
        status_code = 200
        text = DDG_SAMPLE_HTML

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, data=None):
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    from app.discovery.search.duckduckgo_html import DuckDuckGoHtmlSearchProvider

    hits = DuckDuckGoHtmlSearchProvider(min_delay_seconds=0).search_hits("software agency germany", count=5)
    assert len(hits) == 1
    assert "agency-de.example" in hits[0].url


def test_pipeline_public_web_mock_finds_client_companies(db_session, monkeypatch):
    MockWebProvider.calls = []
    monkeypatch.setattr("app.discovery.pipeline.get_web_search_provider", lambda s=None: MockWebProvider())
    monkeypatch.setattr(
        "app.discovery.agent.orchestrator.wikipedia_search_companies",
        lambda q, limit=3: [],
    )

    home = (FIXTURES / "agency_home.html").read_text()
    case = (FIXTURES / "case_study_fintech.html").read_text()

    def fake_fetch(self, url):
        if "fintech" in url:
            return 200, case, None
        return 200, home, None

    monkeypatch.setattr(HttpFetcher, "fetch", fake_fetch)

    job = DiscoveryJob(
        name="Public web auto",
        status="pending",
        search_query="",
        config_json=json.dumps(
            {
                "source_types": ["agency_case_study"],
                "seed_urls": [],
                "seed_mode": "web_and_manual",
                "target_countries": ["germany", "united_states"],
                "description": "SaaS development agencies with case studies",
                "max_agencies": 5,
                "max_pages": 10,
                "generated_queries": [
                    {"text": "Germany custom software agency portfolio", "brave_country_code": "DE"},
                    {"text": "United States SaaS agency case studies", "brave_country_code": "US"},
                ],
            }
        ),
    )
    db_session.add(job)
    db_session.commit()

    from app.discovery.pipeline import run_discovery_pipeline

    run_discovery_pipeline(db_session, job.id, cancel_flag={})
    db_session.refresh(job)
    assert job.status == "completed", job.error_message
    assert job.brave_queries_executed >= 2
    assert job.brave_unique_domains >= 1
    assert len(MockWebProvider.calls) >= 2

    results = db_session.query(DiscoveryJobResult).filter_by(job_id=job.id).all()
    assert results
    assert any("Northwind" in r.customer_name for r in results)


def test_pipeline_manual_seeds_still_work(db_session, monkeypatch):
    monkeypatch.setattr("app.discovery.pipeline.get_web_search_provider", lambda s=None: MockWebProvider())
    monkeypatch.setattr(
        "app.discovery.agent.orchestrator.wikipedia_search_companies",
        lambda q, limit=3: [],
    )
    home = (FIXTURES / "agency_home.html").read_text()
    case = (FIXTURES / "case_study_fintech.html").read_text()

    def fake_fetch(self, url):
        if "fintech" in url:
            return 200, case, None
        return 200, home, None

    monkeypatch.setattr(HttpFetcher, "fetch", fake_fetch)

    job = DiscoveryJob(
        name="Manual",
        status="pending",
        config_json=json.dumps(
            {
                "source_types": ["agency_case_study"],
                "seed_urls": ["https://acme-dev.example"],
                "seed_mode": "manual_only",
                "max_pages": 5,
            }
        ),
    )
    db_session.add(job)
    db_session.commit()

    from app.discovery.pipeline import run_discovery_pipeline

    run_discovery_pipeline(db_session, job.id, cancel_flag={})
    db_session.refresh(job)
    assert job.status == "completed"
    assert db_session.query(DiscoveryJobResult).filter_by(job_id=job.id).count() >= 1


def test_get_search_api_status_always_ready(db_session):
    from app.discovery.search.factory import get_search_api_status

    status = get_search_api_status(db_session)
    assert status["ready"] is True
    assert status["provider"] == "public_web"

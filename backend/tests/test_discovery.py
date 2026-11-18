import pytest

from app.core.domain import normalize_domain
from app.discovery.crawl.case_study import (
    find_case_study_links,
    parse_case_study_page,
)
from app.discovery.crawl.fetcher import HttpFetcher, RobotsCache
from app.discovery.persistence import persist_finding
from app.discovery.types import DiscoveryFinding
from app.models import Company, DiscoveryJob
from app.models.discovery import CaseStudy, CaseStudyCustomer, DiscoveryJobResult


FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"


def test_normalize_domain_examples():
    assert normalize_domain("https://WWW.Example.COM/x") == "example.com"
    assert normalize_domain("northwind-payments.example") == "northwind-payments.example"


def test_find_case_study_links():
    html = (FIXTURES / "agency_home.html").read_text()
    links = find_case_study_links("https://acme-dev.example", html)
    assert any("case-studies" in l for l in links)
    assert any("portfolio" in l for l in links)


def test_parse_case_study_extracts_customer():
    html = (FIXTURES / "case_study_fintech.html").read_text()
    parsed = parse_case_study_page(
        page_url="https://acme-dev.example/case-studies/fintech-app.html",
        html=html,
        agency_name="Acme Dev Studio",
        agency_website="https://acme-dev.example",
        source_type="agency_case_study",
    )
    assert parsed is not None
    assert parsed.title == "Fintech mobile banking app"
    assert any(
        c.customer_name == "Northwind Payments" and c.evidence_type == "labeled_client"
        for c in parsed.customers
    )


def test_robots_txt_blocks(monkeypatch):
    cache = RobotsCache()

    class FakeParser:
        def can_fetch(self, agent, url):
            return False

    cache._parsers["https://blocked.example"] = FakeParser()
    assert cache.allowed("https://blocked.example/page") is False


def test_fetcher_respects_robots():
    fetcher = HttpFetcher(robots=RobotsCache())
    cache = fetcher.robots
    cache._parsers["https://deny.example"] = type("P", (), {"can_fetch": lambda s, a, u: False})()
    status, html, err = fetcher.fetch("https://deny.example/page")
    assert html is None
    assert "robots" in (err or "").lower()
    fetcher.close()


def test_invalid_url_handling():
    fetcher = HttpFetcher(max_retries=0, min_delay_seconds=0)
    status, html, err = fetcher.fetch("https://127.0.0.1:1/invalid-host-pomlead-test")
    assert html is None
    assert err is not None
    fetcher.close()


def test_persist_finding_duplicate_company(db_session):
    company = Company(name="Northwind Payments", normalized_domain="northwind-payments.example", website="https://northwind-payments.example")
    db_session.add(company)
    job = DiscoveryJob(name="Test job", status="running", search_query="x")
    db_session.add(job)
    db_session.commit()

    finding = DiscoveryFinding(
        source_type="agency_case_study",
        agency_name="Acme Dev Studio",
        agency_website="https://acme-dev.example",
        customer_name="Northwind Payments",
        customer_website="https://northwind-payments.example",
        customer_domain="northwind-payments.example",
        case_study_url="https://acme-dev.example/case-studies/fintech-app.html",
        project_description="Rebuild mobile app",
        source_excerpt="Client: Northwind Payments",
    )
    r1 = persist_finding(db_session, job, finding)
    finding2 = DiscoveryFinding(
        source_type="agency_case_study",
        agency_name="Other Agency",
        agency_website="https://other-agency.example",
        customer_name="Northwind Payments",
        customer_website="https://northwind-payments.example",
        customer_domain="northwind-payments.example",
        case_study_url="https://other-agency.example/work/northwind.html",
        project_description="API integration",
        source_excerpt="Customer: Northwind Payments",
    )
    r2 = persist_finding(db_session, job, finding2)
    assert r1.existing_company_id == company.id
    assert r2.existing_company_id == company.id
    assert db_session.query(CaseStudy).count() == 2
    assert db_session.query(CaseStudyCustomer).count() == 2


def test_multiple_case_studies_one_company(db_session):
    job = DiscoveryJob(name="J", status="running")
    db_session.add(job)
    db_session.commit()
    for idx in range(2):
        persist_finding(
            db_session,
            job,
            DiscoveryFinding(
                source_type="agency_case_study",
                agency_name="Agency",
                agency_website="https://agency.example",
                customer_name="Beta Corp",
                customer_website="https://beta.example",
                customer_domain="beta.example",
                case_study_url=f"https://agency.example/case-{idx}.html",
                project_description=f"Project {idx}",
                source_excerpt="excerpt",
            ),
        )
    customers = db_session.query(CaseStudyCustomer).filter_by(normalized_domain="beta.example").all()
    assert len(customers) == 2


@pytest.fixture
def db_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database import Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


def test_pipeline_fails_without_urls(db_session, monkeypatch):
    monkeypatch.setattr(
        "app.discovery.agent.orchestrator.wikipedia_search_companies",
        lambda q, limit=3: [],
    )
    job = DiscoveryJob(name="Empty", status="pending", search_query="software agency", config_json='{"source_types":["agency_case_study"],"seed_urls":[]}')
    db_session.add(job)
    db_session.commit()

    from app.discovery.pipeline import run_discovery_pipeline

    run_discovery_pipeline(db_session, job.id, cancel_flag={})
    db_session.refresh(job)
    assert job.status in ("failed", "blocked") or (job.status == "completed" and job.completion_detail == "blocked")
    assert job.error_message or job.completion_detail == "blocked"


def test_manual_url_discovery_pipeline(db_session, monkeypatch):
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
        config_json='{"source_types":["agency_case_study"],"seed_urls":["https://acme-dev.example"],"max_pages":5}',
    )
    db_session.add(job)
    db_session.commit()

    from app.discovery.pipeline import run_discovery_pipeline

    run_discovery_pipeline(db_session, job.id, cancel_flag={})
    db_session.refresh(job)
    assert job.status == "completed"
    assert db_session.query(DiscoveryJobResult).filter_by(job_id=job.id).count() >= 1


@pytest.mark.asyncio
async def test_discovery_job_create_api(async_client):
    r = await async_client.post(
        "/api/v1/discovery/jobs",
        json={
            "name": "Empty",
            "search_query": "software agency",
            "source_types": ["agency_case_study"],
            "seed_urls": [],
            "auto_start": False,
        },
    )
    assert r.status_code == 201
    assert r.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_discovery_job_create_auto_start(async_client, monkeypatch):
    class FakeTask:
        id = "fake-celery-task-id"

    def fake_delay(job_id):
        assert isinstance(job_id, int)
        return FakeTask()

    monkeypatch.setattr(
        "app.services.discovery_jobs.run_discovery_job_task.delay",
        fake_delay,
    )
    r = await async_client.post(
        "/api/v1/discovery/jobs",
        json={
            "search_query": "software development agency case study",
            "source_types": ["agency_case_study", "search_engine"],
            "max_agencies": 5,
            "max_pages": 15,
            "auto_start": True,
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "queued"
    assert body["celery_task_id"] == "fake-celery-task-id"
    assert body["updated_at"] is not None

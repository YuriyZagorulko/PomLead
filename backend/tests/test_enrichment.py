import pytest
from httpx import AsyncClient

from app.core.enums import NormalizedRole
from app.email_enrichment.providers.hunter import MockHunterProvider
from app.email_enrichment.roles import compute_priority_score, normalize_role, role_matches_targets
from app.models import Company, Contact, DiscoveryJob
from app.models.discovery import DiscoveryJobResult
from app.services.contact_crud import contact_eligible_for_sending


@pytest.mark.asyncio
async def test_load_historical_discovery_job_and_results(async_client: AsyncClient):
    create = await async_client.post(
        "/api/v1/discovery/jobs",
        json={"name": "Hist", "search_query": "x", "seed_urls": ["https://example.com"], "auto_start": False},
    )
    assert create.status_code == 201
    job_id = create.json()["id"]

    get_job = await async_client.get(f"/api/v1/discovery/jobs/{job_id}")
    assert get_job.status_code == 200
    assert get_job.json()["id"] == job_id

    results = await async_client.get(f"/api/v1/discovery/jobs/{job_id}/results")
    assert results.status_code == 200
    assert results.json()["total"] == 0


@pytest.mark.asyncio
async def test_invalid_discovery_job_id(async_client: AsyncClient):
    r = await async_client.get("/api/v1/discovery/jobs/999999")
    assert r.status_code == 404


def test_role_normalization():
    assert normalize_role("Co-Founder & CEO") == NormalizedRole.CO_FOUNDER
    assert normalize_role("VP of Engineering") == NormalizedRole.VP_ENGINEERING
    assert role_matches_targets(NormalizedRole.CEO, ["ceo"])


def test_priority_score_explanation():
    score, expl = compute_priority_score(
        normalized_role=NormalizedRole.CEO,
        email_status="provider_discovered",
        verification_status="valid",
        discovery_method="hunter_domain_search",
    )
    assert score > 0
    assert "CEO" in expl or "ceo" in expl


def test_mock_hunter_domain_search():
    provider = MockHunterProvider()
    people = provider.domain_search("acme.example", limit=5)
    assert len(people) == 1
    assert people[0].audit.get("is_mock") is True


def test_do_not_contact_blocks_sending():
    c = Contact(email="a@b.com", email_status="verified", suppressed=False, do_not_contact=True)
    assert contact_eligible_for_sending(c) is False


def test_manual_lock_preservation(db_session):
    from app.email_enrichment.pipeline import import_results_to_crm
    from app.models.enrichment import ContactDiscoveryJob, ContactDiscoveryResult

    company = Company(name="Co", normalized_domain="co.example", website="https://co.example")
    db_session.add(company)
    contact = Contact(
        company_id=None,
        first_name="Manual",
        last_name="User",
        email="boss@co.example",
        manual_lock=True,
        job_title="CEO",
    )
    db_session.add(contact)
    db_session.flush()
    contact.company_id = company.id
    job = ContactDiscoveryJob(name="J", status="completed", config_json="{}")
    db_session.add(job)
    db_session.flush()
    row = ContactDiscoveryResult(
        job_id=job.id,
        company_id=company.id,
        first_name="Auto",
        last_name="Bot",
        email="boss@co.example",
        email_status="provider_discovered",
        contact_id=contact.id,
        import_status="pending",
    )
    db_session.add(row)
    db_session.commit()

    import_results_to_crm(db_session, [row.id])
    db_session.refresh(contact)
    assert contact.first_name == "Manual"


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

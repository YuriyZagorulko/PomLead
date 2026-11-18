from __future__ import annotations

import os

import pytest

from app.people_search.dedupe import make_unified_person_key, merge_hits
from app.people_search.email_status import normalize_email_status
from app.people_search.enrichment import enrich_people_confirmed, estimate_for_people
from app.people_search.orchestrator import UnifiedPeopleSearchService
from app.people_search.planner import plan_criteria_from_description
from app.people_search.providers.mocks import MockApolloPeopleProvider, MockProspeoPeopleProvider
from app.people_search.types import PersonSearchCriteria, ProviderPersonHit, UnifiedPersonCandidate


@pytest.fixture(autouse=True)
def mock_providers_env(monkeypatch):
    monkeypatch.setenv("POMLEAD_MOCK_PROVIDERS", "1")


def test_email_status_normalization():
    assert normalize_email_status("valid", has_email=True) == "valid"
    assert normalize_email_status("accept_all", has_email=True) == "accept_all"
    assert normalize_email_status(None, has_email=False) == "not_found"


def test_dedupe_same_person_two_providers():
    hits = [
        ProviderPersonHit(
            provider="apollo",
            provider_person_id="1",
            first_name="Taylor",
            last_name="Chen",
            full_name="Taylor Chen",
            job_title="CTO",
            company_name="Acme SaaS",
            company_domain="acme.example",
            country="US",
            linkedin_url="https://linkedin.com/in/taylor-chen-mock",
        ),
        ProviderPersonHit(
            provider="prospeo",
            provider_person_id="2",
            first_name="Taylor",
            last_name="Chen",
            full_name="Taylor Chen",
            job_title="Chief Technology Officer",
            company_name="Acme SaaS",
            company_domain="acme.example",
            country="Germany",
            linkedin_url="https://linkedin.com/in/taylor-chen-mock",
        ),
    ]
    merged = merge_hits(hits)
    assert len(merged) == 1
    assert set(merged[0].providers) == {"apollo", "prospeo"}


def test_dedupe_different_people_same_name():
    a = ProviderPersonHit(
        provider="apollo",
        provider_person_id="a",
        first_name="John",
        last_name="Smith",
        full_name="John Smith",
        job_title="CEO",
        company_name="Alpha",
        company_domain="alpha.example",
    )
    b = ProviderPersonHit(
        provider="apollo",
        provider_person_id="b",
        first_name="John",
        last_name="Smith",
        full_name="John Smith",
        job_title="CEO",
        company_name="Beta",
        company_domain="beta.example",
    )
    merged = merge_hits([a, b])
    assert len(merged) == 2


def test_unified_search_partial_provider_failure():
    apollo = MockApolloPeopleProvider()

    class FailingProvider(MockProspeoPeopleProvider):
        def search_people(self, criteria: PersonSearchCriteria):
            from app.people_search.types import ProviderOperationResult

            return ProviderOperationResult(ok=False, error_code="authentication", message="bad key")

    service = UnifiedPeopleSearchService([apollo, FailingProvider()])
    criteria = plan_criteria_from_description("CTOs in Germany")
    people, slices = service.search(criteria)
    assert len(people) >= 1
    assert any(not s.ok for s in slices)
    assert any(s.ok for s in slices)


def test_enrichment_requires_confirmation():
    from app.people_search.runner import run_people_search_enrichment

    with pytest.raises(ValueError, match="confirmation"):
        run_people_search_enrichment(None, 1, [1], user_confirmed=False)  # type: ignore[arg-type]


def test_dedupe_same_name_same_company_different_ids():
    a = ProviderPersonHit(
        provider="apollo",
        provider_person_id="id-a",
        first_name="John",
        last_name="Smith",
        full_name="John Smith",
        job_title="CEO",
        company_name="Acme",
        company_domain="acme.example",
    )
    b = ProviderPersonHit(
        provider="apollo",
        provider_person_id="id-b",
        first_name="John",
        last_name="Smith",
        full_name="John Smith",
        job_title="CFO",
        company_name="Acme",
        company_domain="acme.example",
    )
    assert len(merge_hits([a, b])) == 2


def test_dedupe_linkedin_url_variants():
    base = dict(
        provider="apollo",
        provider_person_id="1",
        first_name="A",
        last_name="B",
        full_name="A B",
        job_title="CTO",
        company_name="Co",
        company_domain="co.example",
    )
    h1 = ProviderPersonHit(linkedin_url="https://www.linkedin.com/in/foo-bar/", **base)
    h2 = ProviderPersonHit(linkedin_url="https://linkedin.com/in/foo-bar", **base)
    assert make_unified_person_key(h1) == make_unified_person_key(h2)
    assert len(merge_hits([h1, h2])) == 1


def test_credit_estimate_not_zero_unknown():
    person = UnifiedPersonCandidate(
        person_key="pid:apollo:x",
        first_name="Taylor",
        last_name="Chen",
        full_name="Taylor Chen",
        job_title="CTO",
        company_name="Acme",
        company_domain="acme.example",
        country=None,
        linkedin_url=None,
        email=None,
        email_status="not_found",
        email_verification_status=None,
        providers=["apollo"],
        provider_records=[],
    )
    est = estimate_for_people([person], ["apollo"])
    assert est["total"] >= 1.0
    assert est.get("estimate_quality") == "approximate"


def test_enrichment_estimate_and_mock_enrich():
    person = UnifiedPersonCandidate(
        person_key="li:taylor-chen-mock",
        first_name="Taylor",
        last_name="Chen",
        full_name="Taylor Chen",
        job_title="CTO",
        company_name="Acme SaaS",
        company_domain="acme.example",
        country="US",
        linkedin_url="https://linkedin.com/in/taylor-chen-mock",
        email=None,
        email_status="not_found",
        email_verification_status=None,
        providers=["apollo"],
        provider_records=[{"provider": "apollo"}],
    )
    est = estimate_for_people([person], ["apollo", "hunter"])
    assert est["total"] >= 0
    providers = [MockApolloPeopleProvider()]
    updated, credits, errors = enrich_people_confirmed([person], providers, provider_ids=["apollo"], verify_emails=False)
    assert updated[0].email
    assert credits["total"] >= 0


def test_planner_extracts_countries_and_roles():
    criteria = plan_criteria_from_description(
        "Find CTOs, Founders and Co-Founders at small B2B SaaS companies in United States, Germany and Denmark."
    )
    assert "United States" in criteria.countries
    assert "Germany" in criteria.countries
    assert criteria.job_titles


@pytest.mark.asyncio
async def test_people_search_api_endpoints(async_client, monkeypatch):
    monkeypatch.setenv("POMLEAD_MOCK_PROVIDERS", "1")
    r = await async_client.post(
        "/api/v1/people-search/jobs",
        json={
            "query_text": "CTOs at B2B SaaS in Germany",
            "providers": ["apollo", "prospeo"],
            "auto_start": False,
        },
    )
    assert r.status_code == 201
    assert r.json()["status"] == "pending"
    prov = await async_client.get("/api/v1/people-search/providers")
    assert prov.status_code == 200
    assert len(prov.json()) == 4


@pytest.mark.asyncio
async def test_people_search_create_auto_start_queues_celery(async_client, monkeypatch):
    class _FakeTask:
        id = "fake-celery-task-id"

    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    monkeypatch.delenv("POMLEAD_INLINE_JOBS", raising=False)
    monkeypatch.setattr(
        "app.services.people_search.run_people_search_job_task.delay",
        lambda job_id: _FakeTask(),
    )
    r = await async_client.post(
        "/api/v1/people-search/jobs",
        json={
            "query_text": "CTOs at B2B SaaS in Germany",
            "providers": ["prospeo"],
            "auto_start": True,
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["celery_task_id"] == "fake-celery-task-id"
    assert body["progress_message"] == "Queued"
    assert body["progress"]["current_stage"] == "queued"

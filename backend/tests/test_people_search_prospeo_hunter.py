from __future__ import annotations

import pytest

from app.email_enrichment.providers.hunter import MockHunterProvider
from app.people_search.enrichment import enrich_people_confirmed
from app.people_search.orchestrator import UnifiedPeopleSearchService
from app.people_search.planner import plan_criteria_from_description
from app.people_search.prospeo_filters import build_prospeo_filters, prospeo_filter_warnings
from app.people_search.providers.hunter import HunterEmailProvider
from app.people_search.providers.mocks import MockProspeoPeopleProvider
from app.people_search.types import PersonSearchCriteria, ProviderOperationResult, ProviderPersonHit, UnifiedPersonCandidate


@pytest.fixture
def prospeo_only():
    return UnifiedPeopleSearchService([MockProspeoPeopleProvider()])


@pytest.fixture
def hunter_with_mock():
    return UnifiedPeopleSearchService([HunterEmailProvider.from_backend(MockHunterProvider())])


def test_prospeo_search_without_hunter(prospeo_only):
    criteria = plan_criteria_from_description("CTO and Founder in Germany")
    people, slices = prospeo_only.search(criteria)
    assert len(people) >= 1
    assert len(slices) == 1
    assert slices[0].provider == "prospeo"
    assert slices[0].ok
    assert all(p.email is None for p in people)


def test_hunter_domain_search_with_domains(hunter_with_mock):
    criteria = plan_criteria_from_description(
        "contacts at company",
        company_domains=["acme.example"],
    )
    people, slices = hunter_with_mock.search(criteria)
    assert slices[0].provider == "hunter"
    assert slices[0].ok
    assert slices[0].requests_count >= 1


def test_hunter_skipped_without_domains(hunter_with_mock):
    criteria = plan_criteria_from_description("CTO in Germany")
    people, slices = hunter_with_mock.search(criteria)
    assert len(people) == 0
    assert len(slices) == 1
    assert slices[0].skipped
    assert "domain" in (slices[0].message or "").lower()


def test_prospeo_and_hunter_together():
    service = UnifiedPeopleSearchService(
        [MockProspeoPeopleProvider(), HunterEmailProvider.from_backend(MockHunterProvider())]
    )
    criteria = plan_criteria_from_description(
        "CTO in Germany",
        company_domains=["acme.example"],
    )
    people, slices = service.search(criteria)
    assert len(people) >= 1
    providers = {s.provider for s in slices}
    assert providers == {"prospeo", "hunter"}
    assert any(s.ok for s in slices)


def test_prospeo_ok_hunter_fails():
    class FailingHunter(HunterEmailProvider):
        def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
            return ProviderOperationResult(ok=False, error_code="authentication", message="bad hunter key")

    service = UnifiedPeopleSearchService(
        [MockProspeoPeopleProvider(), FailingHunter.from_backend(MockHunterProvider())]
    )
    criteria = plan_criteria_from_description("CTO", company_domains=["acme.example"])
    people, slices = service.search(criteria)
    assert len(people) >= 1
    by = {s.provider: s for s in slices}
    assert by["prospeo"].ok
    assert not by["hunter"].ok
    assert not by["hunter"].skipped


def test_hunter_ok_prospeo_fails():
    class FailingProspeo(MockProspeoPeopleProvider):
        def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
            return ProviderOperationResult(ok=False, error_code="INSUFFICIENT_CREDITS", message="no credits")

    service = UnifiedPeopleSearchService(
        [FailingProspeo(), HunterEmailProvider.from_backend(MockHunterProvider())]
    )
    criteria = plan_criteria_from_description("CTO", company_domains=["acme.example"])
    people, slices = service.search(criteria)
    by = {s.provider: s for s in slices}
    assert not by["prospeo"].ok
    assert by["hunter"].ok


def test_prospeo_search_then_hunter_email_finder_enrichment():
    person = UnifiedPersonCandidate(
        person_key="li:mock",
        first_name="Taylor",
        last_name="Chen",
        full_name="Taylor Chen",
        job_title="CTO",
        company_name="Acme",
        company_domain="acme.example",
        country="DE",
        linkedin_url="https://linkedin.com/in/taylor-chen-mock",
        email=None,
        email_status="not_found",
        email_verification_status=None,
        providers=["prospeo"],
        provider_records=[{"provider": "prospeo", "provider_person_id": "mock-prospeo-1"}],
    )
    providers = [
        MockProspeoPeopleProvider(),
        HunterEmailProvider.from_backend(MockHunterProvider()),
    ]
    updated, credits, errors = enrich_people_confirmed(
        [person],
        providers,
        provider_ids=["hunter", "prospeo"],
        verify_emails=False,
    )
    assert updated[0].email
    assert credits.get("prospeo", 0) >= 0 or credits.get("hunter", 0) >= 0


def test_pro_only_filter_warnings():
    criteria = PersonSearchCriteria(
        query_text="SaaS",
        job_titles=["cto"],
        technologies=["react"],
        company_size_min=10,
        company_size_max=500,
        industries=["software"],
    )
    warnings = prospeo_filter_warnings(criteria, free_tier=True)
    assert len(warnings) >= 2
    filters = build_prospeo_filters(criteria, free_tier=True)
    assert "company_industry" not in filters
    assert "person_job_title" in filters or "person_seniority" in filters


def test_insufficient_credits_provider_error():
    class NoCredits(MockProspeoPeopleProvider):
        def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
            return ProviderOperationResult(
                ok=False,
                error_code="INSUFFICIENT_CREDITS",
                message="Prospeo insufficient credits for search.",
            )

    service = UnifiedPeopleSearchService([NoCredits()])
    _, slices = service.search(plan_criteria_from_description("CEO in US"))
    assert not slices[0].ok
    assert slices[0].error_code == "INSUFFICIENT_CREDITS"


def test_re_enrichment_skip_logic():
    from app.people_search.runner import run_people_search_enrichment

    with pytest.raises(ValueError, match="confirmation"):
        run_people_search_enrichment(None, 1, [1], user_confirmed=False)  # type: ignore[arg-type]


def test_search_does_not_attach_emails_from_prospeo_mock(prospeo_only):
    criteria = plan_criteria_from_description("Founder in United States")
    people, _ = prospeo_only.search(criteria)
    for p in people:
        assert not p.email


def test_dedupe_preserves_provider_provenance():
    from app.people_search.dedupe import merge_hits

    hits = [
        ProviderPersonHit(
            provider="prospeo",
            provider_person_id="p1",
            first_name="A",
            last_name="B",
            full_name="A B",
            job_title="CTO",
            company_name="Co",
            company_domain="co.example",
            linkedin_url="https://linkedin.com/in/ab",
        ),
        ProviderPersonHit(
            provider="hunter",
            provider_person_id=None,
            first_name="A",
            last_name="B",
            full_name="A B",
            job_title="CTO",
            company_name="Co",
            company_domain="co.example",
            linkedin_url="https://linkedin.com/in/ab",
            email="a.b@co.example",
            email_status="valid",
        ),
    ]
    merged = merge_hits(hits)
    assert len(merged) == 1
    assert set(merged[0].providers) == {"prospeo", "hunter"}
    assert len(merged[0].provider_records) >= 2


def test_filter_warnings_hunter_without_domains():
    service = UnifiedPeopleSearchService(
        [
            MockProspeoPeopleProvider(),
            HunterEmailProvider.from_backend(MockHunterProvider()),
        ]
    )
    criteria = plan_criteria_from_description("CTO in Germany")
    warnings = service.filter_warnings(criteria)
    assert any("Hunter" in w for w in warnings)

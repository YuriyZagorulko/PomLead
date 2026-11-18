from __future__ import annotations

from datetime import datetime, timezone

from app.people_search.base import PeopleDataProvider, PeopleProviderCapabilities
from app.people_search.types import EmailHit, EmailVerification, PersonSearchCriteria, ProviderOperationResult, ProviderPersonHit


class MockApolloPeopleProvider(PeopleDataProvider):
    provider_id = "apollo"
    display_name = "Apollo.io (mock)"
    capabilities = PeopleProviderCapabilities(
        search_people=True, enrich_person=True, find_email=True, verify_email=False, account_usage=True
    )

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        now = datetime.now(timezone.utc)
        hits = [
            ProviderPersonHit(
                provider="apollo",
                provider_person_id="mock-apollo-1",
                first_name="Taylor",
                last_name="Chen",
                full_name="Taylor Chen",
                job_title="CTO",
                company_name="Acme SaaS",
                company_domain="acme.example",
                country="United States",
                linkedin_url="https://linkedin.com/in/taylor-chen-mock",
                email_status="not_found",
                source_url="mock://apollo/search",
                raw_reference={"is_mock": True},
                searched_at=now,
            )
        ]
        return ProviderOperationResult(ok=True, data=hits, message="Mock Apollo search", credits_used=0.0)

    def enrich_person(self, person: ProviderPersonHit) -> ProviderOperationResult:
        enriched = ProviderPersonHit(
            provider="apollo",
            provider_person_id=person.provider_person_id or "mock-apollo-1",
            first_name=person.first_name or "Taylor",
            last_name=person.last_name or "Chen",
            full_name=person.full_name or "Taylor Chen",
            job_title=person.job_title or "CTO",
            company_name=person.company_name or "Acme SaaS",
            company_domain=person.company_domain or "acme.example",
            country=person.country or "United States",
            linkedin_url=person.linkedin_url,
            email="taylor.chen@acme.example",
            email_status="unknown",
            raw_reference={"is_mock": True, "enriched": True},
        )
        return ProviderOperationResult(ok=True, data=enriched, credits_used=1.0, credits_estimated=1.0)

    def health_check(self) -> ProviderOperationResult:
        return ProviderOperationResult(ok=True, data={"capabilities": self.capability_map(), "is_mock": True})


class MockProspeoPeopleProvider(PeopleDataProvider):
    provider_id = "prospeo"
    display_name = "Prospeo (mock)"
    capabilities = PeopleProviderCapabilities(
        search_people=True, enrich_person=True, find_email=True, verify_email=True, account_usage=True
    )

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        now = datetime.now(timezone.utc)
        hits = [
            ProviderPersonHit(
                provider="prospeo",
                provider_person_id="mock-prospeo-1",
                first_name="Taylor",
                last_name="Chen",
                full_name="Taylor Chen",
                job_title="Chief Technology Officer",
                company_name="Acme SaaS",
                company_domain="acme.example",
                country="Germany",
                linkedin_url="https://linkedin.com/in/taylor-chen-mock",
                email_status="not_found",
                raw_reference={"is_mock": True},
                searched_at=now,
            )
        ]
        return ProviderOperationResult(ok=True, data=hits, credits_used=1.0)

    def enrich_person(self, person: ProviderPersonHit) -> ProviderOperationResult:
        person.email = "taylor.chen@acme.example"
        person.email_status = "valid"
        person.raw_reference = {"is_mock": True}
        return ProviderOperationResult(ok=True, data=person, credits_used=1.0)

    def health_check(self) -> ProviderOperationResult:
        return ProviderOperationResult(ok=True, data={"is_mock": True})


class MockSnovPeopleProvider(PeopleDataProvider):
    provider_id = "snov"
    display_name = "Snov.io (mock)"
    capabilities = PeopleProviderCapabilities(
        search_people=True, enrich_person=True, find_email=True, verify_email=True, account_usage=True
    )

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        return ProviderOperationResult(ok=True, data=[], message="Mock Snov — no results unless domain provided")

    def health_check(self) -> ProviderOperationResult:
        return ProviderOperationResult(ok=True, data={"is_mock": True})

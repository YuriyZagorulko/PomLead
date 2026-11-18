from __future__ import annotations

from dataclasses import dataclass

from app.people_search.types import (
    EmailHit,
    EmailVerification,
    PersonSearchCriteria,
    ProviderOperationResult,
    ProviderPersonHit,
)


@dataclass
class PeopleProviderCapabilities:
    search_people: bool = False
    enrich_person: bool = False
    find_email: bool = False
    verify_email: bool = False
    account_usage: bool = False
    health_check: bool = True


class PeopleDataProvider:
    """Common interface for Apollo, Prospeo, Hunter, and Snov adapters."""

    provider_id: str
    display_name: str
    capabilities: PeopleProviderCapabilities

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        return ProviderOperationResult(
            ok=False,
            error_code="unsupported",
            message=f"{self.display_name} does not support people search on this account.",
        )

    def enrich_person(self, person: ProviderPersonHit) -> ProviderOperationResult:
        return ProviderOperationResult(
            ok=False,
            error_code="unsupported",
            message=f"{self.display_name} does not support person enrichment on this account.",
        )

    def find_email(self, person: ProviderPersonHit, company_domain: str) -> ProviderOperationResult:
        return ProviderOperationResult(
            ok=False,
            error_code="unsupported",
            message=f"{self.display_name} does not support email finder on this account.",
        )

    def verify_email(self, email: str) -> ProviderOperationResult:
        return ProviderOperationResult(
            ok=False,
            error_code="unsupported",
            message=f"{self.display_name} does not support email verification on this account.",
        )

    def get_account_usage(self) -> ProviderOperationResult:
        return ProviderOperationResult(
            ok=False,
            error_code="unsupported",
            message=f"{self.display_name} does not expose account usage.",
        )

    def health_check(self) -> ProviderOperationResult:
        return ProviderOperationResult(ok=True, data={"status": "unknown"})

    def capability_map(self) -> dict[str, bool]:
        c = self.capabilities
        return {
            "search_people": c.search_people,
            "enrich_person": c.enrich_person,
            "find_email": c.find_email,
            "verify_email": c.verify_email,
            "account_usage": c.account_usage,
            "health_check": c.health_check,
        }

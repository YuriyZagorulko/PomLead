from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProviderCapabilities:
    domain_search: bool = False
    person_search: bool = False
    email_finder: bool = False
    email_verification: bool = False


@dataclass
class DiscoveredPerson:
    first_name: str | None
    last_name: str | None
    full_name: str | None
    job_title: str | None
    email: str | None
    linkedin_url: str | None
    source_url: str | None
    discovery_provider: str
    discovery_method: str
    email_status: str
    verification_status: str | None = None
    verification_score: int | None = None
    audit: dict[str, Any] = field(default_factory=dict)


class EmailDiscoveryProvider:
    name: str
    capabilities: ProviderCapabilities

    def domain_search(self, domain: str, *, limit: int = 10) -> list[DiscoveredPerson]:
        raise NotImplementedError

    def email_finder(
        self, *, domain: str, first_name: str, last_name: str
    ) -> DiscoveredPerson | None:
        raise NotImplementedError

    def verify_email(self, email: str) -> tuple[str, int | None, dict[str, Any]]:
        raise NotImplementedError

    def test_connection(self) -> tuple[bool, str]:
        return True, "OK"


class UnsupportedCapabilityError(Exception):
    pass

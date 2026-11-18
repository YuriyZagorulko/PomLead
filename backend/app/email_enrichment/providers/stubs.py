from __future__ import annotations

from app.email_enrichment.providers.base import (
    DiscoveredPerson,
    EmailDiscoveryProvider,
    ProviderCapabilities,
)


class ApolloProvider(EmailDiscoveryProvider):
    name = "apollo"
    capabilities = ProviderCapabilities(domain_search=False, person_search=True, email_finder=True)

    def test_connection(self) -> tuple[bool, str]:
        return False, "Apollo adapter not implemented yet. API integration pending."


class SnovProvider(EmailDiscoveryProvider):
    name = "snov"
    capabilities = ProviderCapabilities(domain_search=True, email_finder=True)

    def test_connection(self) -> tuple[bool, str]:
        return False, "Snov.io adapter not implemented yet. OAuth/API integration pending."


class ProspeoProvider(EmailDiscoveryProvider):
    name = "prospeo"
    capabilities = ProviderCapabilities(email_finder=True)

    def test_connection(self) -> tuple[bool, str]:
        return False, "Prospeo adapter not implemented yet."

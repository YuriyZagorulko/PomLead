from __future__ import annotations

from app.core.enums import DiscoverySourceType
from app.discovery.base import DiscoverySource
from app.discovery.sources.agency import (
    AgencyCaseStudySource,
    AgencyPortfolioSource,
    CompanyDirectorySource,
    CustomerStoriesSource,
    ManualUrlSource,
)


def get_source(source_type: str) -> DiscoverySource | None:
    mapping: dict[str, DiscoverySource] = {
        DiscoverySourceType.AGENCY_CASE_STUDY.value: AgencyCaseStudySource(),
        DiscoverySourceType.AGENCY_PORTFOLIO.value: AgencyPortfolioSource(),
        DiscoverySourceType.CUSTOMER_STORIES.value: CustomerStoriesSource(),
        DiscoverySourceType.COMPANY_DIRECTORY.value: CompanyDirectorySource(),
        DiscoverySourceType.MANUAL_URL.value: ManualUrlSource(),
    }
    return mapping.get(source_type)


def list_source_metadata() -> list[dict[str, str]]:
    from app.core.enums import DISCOVERY_SOURCE_LABELS

    items = []
    for st in DiscoverySourceType:
        if st == DiscoverySourceType.SEARCH_ENGINE:
            continue
        availability = "available"
        if st == DiscoverySourceType.COMPANY_DIRECTORY:
            availability = "not_connected"
        items.append(
            {
                "type": st.value,
                "label": DISCOVERY_SOURCE_LABELS[st],
                "availability": availability,
            }
        )
    items.append(
        {
            "type": DiscoverySourceType.SEARCH_ENGINE.value,
            "label": DISCOVERY_SOURCE_LABELS[DiscoverySourceType.SEARCH_ENGINE],
            "availability": "available",
        }
    )
    return items

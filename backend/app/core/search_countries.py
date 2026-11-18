from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchCountryOption:
    id: str
    label: str
    brave_country_code: str | None  # ISO 3166-1 alpha-2 for Brave `country` param


SEARCH_COUNTRY_OPTIONS: list[SearchCountryOption] = [
    SearchCountryOption("ukraine", "Ukraine", "UA"),
    SearchCountryOption("united_states", "United States", "US"),
    SearchCountryOption("united_kingdom", "United Kingdom", "GB"),
    SearchCountryOption("germany", "Germany", "DE"),
    SearchCountryOption("netherlands", "Netherlands", "NL"),
    SearchCountryOption("switzerland", "Switzerland", "CH"),
    SearchCountryOption("denmark", "Denmark", "DK"),
    SearchCountryOption("france", "France", "FR"),
    SearchCountryOption("poland", "Poland", "PL"),
    SearchCountryOption("romania", "Romania", "RO"),
    SearchCountryOption("sweden", "Sweden", "SE"),
    SearchCountryOption("norway", "Norway", "NO"),
    SearchCountryOption("other", "Other countries", None),
]

SEARCH_COUNTRY_BY_ID: dict[str, SearchCountryOption] = {c.id: c for c in SEARCH_COUNTRY_OPTIONS}


def resolve_country_labels(country_ids: list[str]) -> list[SearchCountryOption]:
    out: list[SearchCountryOption] = []
    for cid in country_ids:
        opt = SEARCH_COUNTRY_BY_ID.get(cid)
        if opt:
            out.append(opt)
    return out

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str
    query: str
    country_code: str | None = None

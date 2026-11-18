from __future__ import annotations

import httpx

from app.discovery.search.base import SearchProvider
from app.discovery.search.types import SearchHit

BRAVE_API_URL = "https://api.search.brave.com/res/v1/web/search"


class BraveSearchProvider(SearchProvider):
    """
    Brave Search API — paid tier after free allowance.
    Configure API key via Settings → Search API or BRAVE_SEARCH_API_KEY env var.
    """

    name = "brave"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def _request(self, query: str, *, count: int, country: str | None, offset: int) -> dict:
        headers = {"Accept": "application/json", "X-Subscription-Token": self.api_key}
        params: dict[str, str | int] = {
            "q": query,
            "count": min(max(count, 1), 20),
            "offset": max(offset, 0),
        }
        if country:
            params["country"] = country.upper()
        with httpx.Client(timeout=25.0) as client:
            resp = client.get(BRAVE_API_URL, headers=headers, params=params)
            resp.raise_for_status()
            return resp.json()

    def search_hits(
        self,
        query: str,
        *,
        count: int = 10,
        country: str | None = None,
        offset: int = 0,
    ) -> list[SearchHit]:
        data = self._request(query, count=count, country=country, offset=offset)
        hits: list[SearchHit] = []
        for item in data.get("web", {}).get("results", []):
            url = item.get("url")
            if not url:
                continue
            hits.append(
                SearchHit(
                    url=url,
                    title=str(item.get("title") or ""),
                    snippet=str(item.get("description") or item.get("snippet") or ""),
                    query=query,
                    country_code=country,
                )
            )
        return hits

    def search(self, query: str, *, count: int = 10) -> list[str]:
        return [h.url for h in self.search_hits(query, count=count)]

    def test_connection(self) -> tuple[bool, str]:
        try:
            results = self.search("software development agency portfolio", count=1)
            if results:
                return True, "Brave Search API connected successfully."
            return True, "Brave Search API connected (no results for probe query)."
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (402, 429):
                return False, f"Brave API quota/rate limit (HTTP {exc.response.status_code})."
            return False, f"Brave API HTTP {exc.response.status_code}: {exc.response.text[:200]}"
        except Exception as exc:
            return False, str(exc)

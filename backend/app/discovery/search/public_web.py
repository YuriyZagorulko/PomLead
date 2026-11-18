from __future__ import annotations

from app.discovery.search.duckduckgo_html import DuckDuckGoHtmlSearchProvider
from app.discovery.search.types import SearchHit


class PublicWebSearchProvider:
    """
    Autonomous public-web discovery without paid search API keys.
    Uses publicly accessible HTML search interfaces with rate limiting.
    """

    name = "public_web"

    def __init__(self) -> None:
        self._engines = [DuckDuckGoHtmlSearchProvider(min_delay_seconds=1.0)]

    def search_hits(
        self,
        query: str,
        *,
        count: int = 10,
        country: str | None = None,
        offset: int = 0,
    ) -> list[SearchHit]:
        last_error: Exception | None = None
        for engine in self._engines:
            try:
                return engine.search_hits(query, count=count, country=country, offset=offset)
            except Exception as exc:
                last_error = exc
                continue
        if last_error:
            raise last_error
        return []

    def search(self, query: str, *, count: int = 10) -> list[str]:
        return [h.url for h in self.search_hits(query, count=count)]

    def test_connection(self) -> tuple[bool, str]:
        return self._engines[0].test_connection()

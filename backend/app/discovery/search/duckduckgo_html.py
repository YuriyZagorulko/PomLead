from __future__ import annotations

import re
import time
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup

from app.discovery.crawl.fetcher import DEFAULT_USER_AGENT
from app.discovery.search.types import SearchHit

DDG_HTML_URL = "https://html.duckduckgo.com/html/"

# DuckDuckGo `kl` region hints (optional; query text still carries country labels).
_COUNTRY_KL: dict[str, str] = {
    "US": "us-en",
    "GB": "uk-en",
    "DE": "de-de",
    "NL": "nl-nl",
    "CH": "de-ch",
    "DK": "dk-da",
    "FR": "fr-fr",
    "PL": "pl-pl",
    "SE": "se-sv",
    "NO": "no-no",
    "UA": "ua-uk",
}


def _unwrap_ddg_href(href: str) -> str:
    if not href:
        return href
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        if "uddg" in qs:
            return unquote(qs["uddg"][0])
    return href


def soup_has_results(html: str) -> bool:
    return "result__a" in html


def _looks_like_bot_challenge(html: str) -> bool:
    lower = html.lower()
    return "bots use duckduckgo" in lower or ("anomaly" in lower and "result__a" not in html)


class DuckDuckGoHtmlSearchProvider:
    """
    Public HTML search results (no API key). Respects rate limits via caller delays.
    If blocked, raises with a message so the pipeline can try other sources or report clearly.
    """

    name = "duckduckgo_html"

    def __init__(self, *, min_delay_seconds: float = 1.0) -> None:
        self.min_delay_seconds = min_delay_seconds
        self._last_request = 0.0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.min_delay_seconds:
            time.sleep(self.min_delay_seconds - elapsed)

    def search_hits(
        self,
        query: str,
        *,
        count: int = 10,
        country: str | None = None,
        offset: int = 0,
    ) -> list[SearchHit]:
        self._throttle()
        data = {"q": query, "s": str(max(offset, 0))}
        kl = _COUNTRY_KL.get((country or "").upper())
        if kl:
            data["kl"] = kl

        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html",
        }
        with httpx.Client(follow_redirects=True, timeout=25.0, headers=headers) as client:
            resp = client.post(DDG_HTML_URL, data=data)
            self._last_request = time.monotonic()
            if resp.status_code in (403, 429, 503):
                raise RuntimeError(
                    f"Public web search temporarily unavailable (HTTP {resp.status_code}). "
                    "Try again later or add optional manual seed URLs."
                )
            resp.raise_for_status()
            html = resp.text

        if not soup_has_results(html) and _looks_like_bot_challenge(html):
            raise RuntimeError(
                "Public web search returned a bot-protection page (no parseable results). "
                "DuckDuckGo may block automated access from this network. "
                "Try again later, run from a different network, or add optional manual seed URLs."
            )

        if re.search(r"captcha", html, re.I) and not soup_has_results(html):
            raise RuntimeError(
                "Public web search blocked automated access (CAPTCHA). "
                "Try again later, adjust rate limits, or add optional manual seed URLs."
            )

        soup = BeautifulSoup(html, "lxml")
        hits: list[SearchHit] = []
        for link in soup.select("a.result__a"):
            url = _unwrap_ddg_href(link.get("href") or "")
            if not url or not url.startswith("http"):
                continue
            title = link.get_text(strip=True)
            snippet_el = link.find_parent("div", class_="result")
            snippet = ""
            if snippet_el:
                sn = snippet_el.select_one(".result__snippet")
                if sn:
                    snippet = sn.get_text(" ", strip=True)
            hits.append(
                SearchHit(
                    url=url,
                    title=title,
                    snippet=snippet,
                    query=query,
                    country_code=country,
                )
            )
            if len(hits) >= count:
                break
        return hits

    def search(self, query: str, *, count: int = 10) -> list[str]:
        return [h.url for h in self.search_hits(query, count=count)]

    def test_connection(self) -> tuple[bool, str]:
        try:
            hits = self.search_hits("software development agency portfolio", count=1)
            if hits:
                return True, "Public web search (DuckDuckGo HTML) returned results."
            return True, "Public web search reachable (no results for probe query)."
        except Exception as exc:
            return False, str(exc)

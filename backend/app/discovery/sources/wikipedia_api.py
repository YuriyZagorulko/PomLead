from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

import time

WIKI_API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "PomLeadDiscovery/0.3 (B2B lead research; mailto:discovery@localhost)"


def _wiki_get(params: dict) -> dict:
    url = WIKI_API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            time.sleep(2.0)
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError:
                raise RuntimeError("Wikipedia API rate limited (429)") from exc
        raise RuntimeError(f"Wikipedia API HTTP {exc.code}: {exc.reason}") from exc


def wikipedia_search_companies(query: str, *, limit: int = 5) -> list[dict]:
    """Public Wikipedia API — no API key. Returns real article titles/snippets."""
    data = _wiki_get(
        {
            "action": "query",
            "list": "search",
            "format": "json",
            "srlimit": min(limit, 10),
            "srsearch": query,
        }
    )
    out: list[dict] = []
    for item in data.get("query", {}).get("search", []):
        title = item.get("title") or ""
        if not title or title.startswith("List of"):
            continue
        out.append(
            {
                "name": title,
                "snippet": item.get("snippet", ""),
                "source_url": f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
                "source_type": "wikipedia_api",
            }
        )
    return out


def wikipedia_company_website(title: str) -> str | None:
    """Resolve official website from Wikipedia intro text — best effort."""
    data = _wiki_get(
        {
            "action": "query",
            "format": "json",
            "prop": "extracts|info",
            "inprop": "url",
            "exintro": 1,
            "explaintext": 1,
            "titles": title,
        }
    )
    pages = data.get("query", {}).get("pages", {})
    for page in pages.values():
        extract = page.get("extract") or ""
        for token in extract.split():
            if token.startswith("http") and "wikipedia" not in token.lower():
                return token.rstrip(".,)")
    return None

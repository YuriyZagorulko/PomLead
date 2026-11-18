from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

GITHUB_API = "https://api.github.com"
USER_AGENT = "PomLeadDiscovery/0.3 (B2B lead research; mailto:discovery@localhost)"


def github_search_organizations(query: str, *, limit: int = 5) -> list[dict]:
    """Public GitHub Search API — real org profiles (no auth; low rate limit)."""
    q = urllib.parse.quote(f"{query} type:org")
    url = f"{GITHUB_API}/search/users?q={q}&per_page={min(limit, 10)}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub API HTTP {exc.code}") from exc

    out: list[dict] = []
    for item in data.get("items", []):
        login = item.get("login") or ""
        if not login:
            continue
        out.append(
            {
                "name": login.replace("-", " ").title(),
                "snippet": f"GitHub organization: {login}",
                "source_url": item.get("html_url") or f"https://github.com/{login}",
                "website": f"https://github.com/{login}",
                "source_type": "github_api",
            }
        )
    return out

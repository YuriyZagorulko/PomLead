from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.company_research.schemas import FetchSummary
from app.discovery.crawl.fetcher import HttpFetcher

_PATH_CANDIDATES = (
    "",
    "/about",
    "/about-us",
    "/company",
    "/products",
    "/product",
    "/services",
    "/solutions",
    "/careers",
    "/jobs",
)


def _extract_text(html: str, max_chars: int = 4000) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    text = re.sub(r"\s+", " ", text)
    return text[:max_chars]


def fetch_public_company_info(fetcher: HttpFetcher, website_url: str) -> FetchSummary:
    summary = FetchSummary()
    parsed = urlparse(website_url)
    if parsed.scheme not in ("http", "https"):
        summary.errors.append("Invalid website URL")
        return summary
    base = f"{parsed.scheme}://{parsed.netloc}"
    for path in _PATH_CANDIDATES:
        url = base if not path else urljoin(base, path)
        status, html, err = fetcher.fetch(url)
        if err or not html or (status and status >= 400):
            if path == "":
                summary.errors.append(err or f"Homepage HTTP {status}")
            continue
        summary.pages_fetched.append(url)
        snippet = _extract_text(html, max_chars=2500)
        if snippet:
            summary.text_snippets.append(f"[{url}]\n{snippet}")
        if len(summary.pages_fetched) >= 4:
            break
    return summary

from __future__ import annotations

import time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

DEFAULT_USER_AGENT = "PomLeadDiscoveryBot/0.2 (+https://localhost; respectful crawler)"


class RobotsCache:
    def __init__(self) -> None:
        self._parsers: dict[str, RobotFileParser | None] = {}

    def allowed(self, url: str, user_agent: str = DEFAULT_USER_AGENT) -> bool:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._parsers:
            rp = RobotFileParser()
            robots_url = urljoin(base, "/robots.txt")
            try:
                rp.set_url(robots_url)
                rp.read()
                self._parsers[base] = rp
            except Exception:
                self._parsers[base] = None
        parser = self._parsers[base]
        if parser is None:
            return True
        return parser.can_fetch(user_agent, url)


class HttpFetcher:
    def __init__(
        self,
        *,
        timeout: float = 20.0,
        max_retries: int = 2,
        min_delay_seconds: float = 0.5,
        robots: RobotsCache | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_delay_seconds = min_delay_seconds
        self.robots = robots or RobotsCache()
        self._client = client
        self._owns_client = client is None
        self._last_fetch = 0.0

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                follow_redirects=True,
                timeout=self.timeout,
                headers={"User-Agent": DEFAULT_USER_AGENT},
            )
        return self._client

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()

    def fetch(self, url: str) -> tuple[int | None, str | None, str | None]:
        """Returns (status_code, html, error_message)."""
        if not self.robots.allowed(url):
            return None, None, "Blocked by robots.txt"

        elapsed = time.monotonic() - self._last_fetch
        if elapsed < self.min_delay_seconds:
            time.sleep(self.min_delay_seconds - elapsed)

        last_err: str | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._get_client().get(url)
                self._last_fetch = time.monotonic()
                if resp.status_code >= 400:
                    return resp.status_code, None, f"HTTP {resp.status_code}"
                content_type = resp.headers.get("content-type", "")
                if "text/html" not in content_type and "application/xhtml" not in content_type:
                    return resp.status_code, None, "Non-HTML response"
                return resp.status_code, resp.text, None
            except httpx.TimeoutException:
                last_err = "Timeout"
            except httpx.RequestError as exc:
                last_err = str(exc)
            if attempt < self.max_retries:
                time.sleep(0.5 * (attempt + 1))
        return None, None, last_err or "Request failed"

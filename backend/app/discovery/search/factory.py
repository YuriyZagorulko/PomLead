from __future__ import annotations

from sqlalchemy.orm import Session

from app.discovery.search.base import SearchProvider
from app.discovery.search.public_web import PublicWebSearchProvider


def get_web_search_provider(_session: Session | None = None) -> SearchProvider:
    """Default discovery search: public web (no API key required)."""
    return PublicWebSearchProvider()


def get_search_api_status(_session: Session) -> dict[str, str | bool | None]:
    """Discovery readiness — public web requires no Settings configuration."""
    return {
        "ready": True,
        "provider": "public_web",
        "message": "Public web discovery is enabled. No paid search API key is required.",
        "source": "public_web",
    }


# Backward-compatible alias used by optional legacy Settings test.
def get_search_provider(session: Session) -> SearchProvider:
    return get_web_search_provider(session)


def assert_search_provider_for_automatic_discovery(
    _session: Session, *, seed_mode: str, seed_urls: list[str]
) -> None:
    """No preflight API key check — only validate manual-only mode has seeds."""
    mode = _normalize_seed_mode(seed_mode)
    if mode == "manual_only" and not seed_urls:
        from app.discovery.search.base import SearchNotConfiguredError

        raise SearchNotConfiguredError("Manual seeds only mode requires at least one manual seed URL.")


def _normalize_seed_mode(seed_mode: str) -> str:
    if seed_mode in ("brave_and_manual", "web_and_manual", ""):
        return "web_and_manual"
    return seed_mode

from __future__ import annotations

import json
from typing import Any

import httpx

from app.email_enrichment.providers.base import (
    DiscoveredPerson,
    EmailDiscoveryProvider,
    ProviderCapabilities,
)
from app.email_enrichment.providers.hunter_errors import HunterApiError, classify_hunter_error
from app.email_enrichment.roles import split_name

HUNTER_BASE = "https://api.hunter.io/v2"

# Credit rules (Hunter help center, verify on hunter.io before production budgeting):
# - Domain Search: 1 credit per 1–10 emails returned for a domain
# - Email Finder: 1 credit when an email is found (no charge if not found)
# - Email Verifier: 0.5 credits per verification call


class HunterProvider(EmailDiscoveryProvider):
    name = "hunter"
    capabilities = ProviderCapabilities(
        domain_search=True,
        person_search=False,
        email_finder=True,
        email_verification=True,
    )

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        params = {**params, "api_key": self.api_key}
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.get(f"{HUNTER_BASE}{path}", params=params)
                if resp.status_code == 429:
                    raise HunterApiError("rate_limit", "Rate limit exceeded", 429)
                if resp.status_code == 401:
                    raise HunterApiError("authentication", "Invalid API key", 401)
                if resp.status_code == 402:
                    raise HunterApiError("insufficient_credits", "Insufficient credits", 402)
                resp.raise_for_status()
                return resp.json()
        except HunterApiError:
            raise
        except httpx.HTTPStatusError as exc:
            raise classify_hunter_error(exc) from exc
        except httpx.TimeoutException as exc:
            raise classify_hunter_error(exc) from exc

    def domain_search(self, domain: str, *, limit: int = 10) -> list[DiscoveredPerson]:
        data = self._get("/domain-search", {"domain": domain, "limit": min(limit, 10)})
        emails = data.get("data", {}).get("emails") or []
        out: list[DiscoveredPerson] = []
        for item in emails:
            email = item.get("value")
            if not email:
                continue
            first = item.get("first_name")
            last = item.get("last_name")
            full = f"{first or ''} {last or ''}".strip() or item.get("value")
            fn, ln = first, last
            if not fn and full and "@" not in full:
                fn, ln = split_name(full)
            verification = item.get("verification") or {}
            out.append(
                DiscoveredPerson(
                    first_name=fn,
                    last_name=ln,
                    full_name=full,
                    job_title=item.get("position"),
                    email=email,
                    linkedin_url=item.get("linkedin"),
                    source_url=(item.get("sources") or [{}])[0].get("uri") if item.get("sources") else None,
                    discovery_provider=self.name,
                    discovery_method="hunter_domain_search",
                    email_status="provider_discovered",
                    verification_status=_map_verification(verification.get("status")),
                    verification_score=verification.get("score"),
                    audit={"hunter": {"type": item.get("type"), "seniority": item.get("seniority")}},
                )
            )
        return out

    def email_finder(self, *, domain: str, first_name: str, last_name: str) -> DiscoveredPerson | None:
        data = self._get(
            "/email-finder",
            {"domain": domain, "first_name": first_name, "last_name": last_name},
        )
        d = data.get("data") or {}
        email = d.get("email")
        if not email:
            return None
        verification = d.get("verification") or {}
        return DiscoveredPerson(
            first_name=first_name,
            last_name=last_name,
            full_name=f"{first_name} {last_name}".strip(),
            job_title=d.get("position"),
            email=email,
            linkedin_url=d.get("linkedin_url"),
            source_url=(d.get("sources") or [{}])[0].get("uri") if d.get("sources") else None,
            discovery_provider=self.name,
            discovery_method="hunter_email_finder",
            email_status="provider_discovered",
            verification_status=_map_verification(verification.get("status")),
            verification_score=verification.get("score"),
            audit={"hunter_score": d.get("score"), "operation": "email_finder"},
        )

    def verify_email(self, email: str) -> tuple[str, int | None, dict[str, Any]]:
        data = self._get("/email-verifier", {"email": email})
        d = data.get("data") or {}
        status = _map_verification(d.get("status") or "unknown")
        return status, d.get("score"), {"hunter": {k: d.get(k) for k in ("status", "score", "mx_records", "smtp_server") if k in d}}

    def test_connection(self) -> tuple[bool, str]:
        try:
            self._get("/account", {})
            return True, "Hunter API key is valid."
        except HunterApiError as exc:
            return False, exc.message
        except Exception as exc:
            return False, str(exc)


def _map_verification(status: str | None) -> str | None:
    if not status:
        return None
    if status == "accept_all":
        return "catch_all"
    if status == "valid":
        return "valid"
    if status in ("invalid", "disposable", "webmail"):
        return "invalid" if status == "invalid" else status
    return status


class MockHunterProvider(HunterProvider):
    name = "hunter_mock"

    def __init__(self) -> None:
        self.api_key = "mock"

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        raise HunterApiError("mock", "Mock provider does not use HTTP")

    def domain_search(self, domain: str, *, limit: int = 10) -> list[DiscoveredPerson]:
        return [
            DiscoveredPerson(
                first_name="Alex",
                last_name="Founder",
                full_name="Alex Founder",
                job_title="CEO & Co-Founder",
                email=f"alex@{domain}",
                linkedin_url=None,
                source_url=f"https://{domain}/about",
                discovery_provider="hunter",
                discovery_method="hunter_domain_search",
                email_status="provider_discovered",
                verification_status="valid",
                verification_score=90,
                audit={"is_mock": True},
            )
        ]

    def email_finder(self, *, domain: str, first_name: str, last_name: str) -> DiscoveredPerson | None:
        return DiscoveredPerson(
            first_name=first_name,
            last_name=last_name,
            full_name=f"{first_name} {last_name}",
            job_title="CEO",
            email=f"{first_name.lower()}.{last_name.lower()}@{domain}",
            linkedin_url=None,
            source_url=f"https://{domain}/team",
            discovery_provider="hunter",
            discovery_method="hunter_email_finder",
            email_status="provider_discovered",
            verification_status="valid",
            verification_score=88,
            audit={"is_mock": True, "operation": "email_finder"},
        )

    def verify_email(self, email: str) -> tuple[str, int | None, dict[str, Any]]:
        return "valid", 90, {"is_mock": True, "email": email}

    def test_connection(self) -> tuple[bool, str]:
        return True, "Mock Hunter provider active (no live API calls)."

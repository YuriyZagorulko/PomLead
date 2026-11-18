from __future__ import annotations

import time
from datetime import datetime, timezone

from app.people_search.base import PeopleDataProvider, PeopleProviderCapabilities
from app.people_search.email_status import normalize_email_status
from app.people_search.providers.http_utils import ProviderHttpError, request_json
from app.people_search.types import (
    EmailHit,
    EmailVerification,
    PersonSearchCriteria,
    ProviderOperationResult,
    ProviderPersonHit,
)

SNOV_BASE = "https://api.snov.io/v1"


class SnovPeopleProvider(PeopleDataProvider):
    provider_id = "snov"
    display_name = "Snov.io"
    capabilities = PeopleProviderCapabilities(
        search_people=True,
        enrich_person=True,
        find_email=True,
        verify_email=True,
        account_usage=True,
    )

    def __init__(self, client_id: str, client_secret: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self._token: str | None = None
        self._token_expires: float = 0.0

    def _access_token(self) -> str:
        if self._token and time.time() < self._token_expires - 30:
            return self._token
        data = request_json(
            "POST",
            f"{SNOV_BASE}/oauth/access_token",
            params={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
        )
        token = data.get("access_token")
        if not token:
            raise ProviderHttpError("authentication", "Snov OAuth did not return access_token")
        self._token = token
        self._token_expires = time.time() + float(data.get("expires_in") or 3600)
        return token

    def _auth_params(self) -> dict[str, str]:
        return {"access_token": self._access_token()}

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        if not criteria.company_domains and not criteria.query_text:
            return ProviderOperationResult(
                ok=False,
                error_code="invalid_parameters",
                message="Snov search requires company domains or a query string.",
            )
        hits: list[ProviderPersonHit] = []
        now = datetime.now(timezone.utc)
        try:
            for domain in (criteria.company_domains or [""])[:5]:
                if not domain:
                    continue
                data = request_json(
                    "GET",
                    f"{SNOV_BASE}/get-domain-emails-with-info",
                    params={**self._auth_params(), "domain": domain, "type": "all", "limit": min(criteria.per_page, 20)},
                )
                rows = data if isinstance(data, list) else data.get("emails") or data.get("data") or []
                for row in rows:
                    email = row.get("email")
                    hits.append(
                        ProviderPersonHit(
                            provider=self.provider_id,
                            provider_person_id=str(row.get("id") or ""),
                            first_name=row.get("firstName") or row.get("first_name"),
                            last_name=row.get("lastName") or row.get("last_name"),
                            full_name=row.get("fullName") or row.get("full_name"),
                            job_title=row.get("position") or row.get("job_title"),
                            company_name=row.get("companyName"),
                            company_domain=domain,
                            country=row.get("country"),
                            linkedin_url=row.get("linkedin"),
                            email=email,
                            email_status=normalize_email_status(None, has_email=bool(email)),
                            source_url="https://snov.io/api",
                            searched_at=now,
                        )
                    )
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message)
        return ProviderOperationResult(
            ok=True,
            data=hits,
            credits_estimated=float(len(hits)),
            credits_used=float(len(hits)),
            message=f"Snov returned {len(hits)} records.",
        )

    def find_email(self, person: ProviderPersonHit, company_domain: str) -> ProviderOperationResult:
        if not person.first_name or not person.last_name or not company_domain:
            return ProviderOperationResult(
                ok=False,
                error_code="invalid_parameters",
                message="Snov email finder requires first name, last name, and domain.",
            )
        try:
            data = request_json(
                "POST",
                f"{SNOV_BASE}/get-emails-from-names",
                params=self._auth_params(),
                json_body={
                    "domain": company_domain,
                    "firstName": person.first_name,
                    "lastName": person.last_name,
                },
            )
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message, credits_estimated=1.0)
        emails = data.get("data") or data.get("emails") or []
        if not emails:
            return ProviderOperationResult(ok=True, data=None, credits_estimated=1.0, credits_used=0.0)
        first = emails[0]
        email = first.get("email") if isinstance(first, dict) else str(first)
        hit = EmailHit(
            email=email,
            email_status="unknown",
            source_provider=self.provider_id,
            source_method="snov_email_finder",
        )
        return ProviderOperationResult(ok=True, data=hit, credits_estimated=1.0, credits_used=1.0)

    def verify_email(self, email: str) -> ProviderOperationResult:
        try:
            data = request_json(
                "POST",
                f"{SNOV_BASE}/verify-emails",
                params=self._auth_params(),
                json_body={"emails": [email]},
            )
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message, credits_estimated=0.5)
        row = (data.get("data") or data.get("emails") or [{}])[0]
        status = normalize_email_status(row.get("status"), has_email=True)
        return ProviderOperationResult(
            ok=True,
            data=EmailVerification(email=email, status=status, provider_status=row.get("status")),
            credits_estimated=0.5,
            credits_used=0.5,
        )

    def enrich_person(self, person: ProviderPersonHit) -> ProviderOperationResult:
        if person.email:
            return ProviderOperationResult(ok=True, data=person, credits_used=0.0)
        domain = person.company_domain
        if domain:
            return self.find_email(person, domain)
        return ProviderOperationResult(ok=False, error_code="unsupported", message="Snov enrich needs domain or email.")

    def get_account_usage(self) -> ProviderOperationResult:
        try:
            data = request_json("GET", f"{SNOV_BASE}/get-balance", params=self._auth_params())
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message)
        return ProviderOperationResult(ok=True, data=data)

    def health_check(self) -> ProviderOperationResult:
        try:
            self._access_token()
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message)
        usage = self.get_account_usage()
        if usage.ok:
            return ProviderOperationResult(ok=True, data={"capabilities": self.capability_map(), "account": usage.data})
        return usage

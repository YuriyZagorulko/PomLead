from __future__ import annotations

from datetime import datetime, timezone

from app.email_enrichment.providers.base import DiscoveredPerson
from app.email_enrichment.providers.hunter import HunterProvider, MockHunterProvider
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

HUNTER_BASE = "https://api.hunter.io/v2"


class HunterEmailProvider(PeopleDataProvider):
    """Hunter adapter — domain/email discovery and verification (not a full people database)."""

    provider_id = "hunter"
    display_name = "Hunter.io"
    capabilities = PeopleProviderCapabilities(
        search_people=False,
        enrich_person=False,
        find_email=True,
        verify_email=True,
        account_usage=True,
    )

    def __init__(self, api_key: str, *, email_backend: HunterProvider | None = None) -> None:
        self.api_key = api_key
        self._email = email_backend or HunterProvider(api_key)

    @classmethod
    def from_backend(cls, backend: HunterProvider | MockHunterProvider) -> HunterEmailProvider:
        return cls(api_key=getattr(backend, "api_key", "mock"), email_backend=backend)

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        if not criteria.company_domains:
            return ProviderOperationResult(
                ok=False,
                error_code="unsupported",
                message=(
                    "Hunter is not a people database. Provide company domains to run Domain Search "
                    "(may consume Hunter credits when emails are returned)."
                ),
            )
        hits: list[ProviderPersonHit] = []
        now = datetime.now(timezone.utc)
        credits = 0.0
        for domain in criteria.company_domains[:5]:
            try:
                people = self._email.domain_search(domain, limit=min(criteria.per_page, 10))
            except Exception as exc:
                return ProviderOperationResult(ok=False, error_code="provider_error", message=str(exc))
            if people:
                credits += 1.0
            for p in people:
                hits.append(_discovered_to_hit(p, domain, now))
        return ProviderOperationResult(
            ok=True,
            data=hits,
            credits_estimated=credits,
            credits_used=credits,
            message=(
                f"Hunter domain search returned {len(hits)} contacts across "
                f"{min(len(criteria.company_domains), 5)} domain(s). "
                "Approx. 1 Hunter credit per domain when addresses are returned."
            ),
        )

    def find_email(self, person: ProviderPersonHit, company_domain: str) -> ProviderOperationResult:
        if not person.first_name or not person.last_name or not company_domain:
            return ProviderOperationResult(
                ok=False,
                error_code="invalid_parameters",
                message="Hunter Email Finder requires first name, last name, and company domain.",
            )
        try:
            found = self._email.email_finder(
                domain=company_domain,
                first_name=person.first_name,
                last_name=person.last_name,
            )
        except Exception as exc:
            return ProviderOperationResult(ok=False, error_code="provider_error", message=str(exc), credits_estimated=1.0)
        if not found or not found.email:
            return ProviderOperationResult(
                ok=True,
                data=None,
                message="No email found.",
                credits_estimated=1.0,
                credits_used=0.0,
            )
        status = normalize_email_status(found.verification_status, has_email=True)
        hit = EmailHit(
            email=found.email,
            email_status=status,
            verification_status=status,
            verification_score=found.verification_score,
            source_provider=self.provider_id,
            source_method="hunter_email_finder",
            audit=found.audit,
        )
        return ProviderOperationResult(ok=True, data=hit, credits_estimated=1.0, credits_used=1.0)

    def verify_email(self, email: str) -> ProviderOperationResult:
        try:
            status, score, audit = self._email.verify_email(email)
        except Exception as exc:
            return ProviderOperationResult(ok=False, error_code="provider_error", message=str(exc), credits_estimated=0.5)
        norm = normalize_email_status(status, has_email=True)
        return ProviderOperationResult(
            ok=True,
            data=EmailVerification(email=email, status=norm, score=score, provider_status=status, audit=audit),
            credits_estimated=0.5,
            credits_used=0.5,
        )

    def get_account_usage(self) -> ProviderOperationResult:
        try:
            data = request_json("GET", f"{HUNTER_BASE}/account", params={"api_key": self.api_key})
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message)
        return ProviderOperationResult(ok=True, data=data.get("data") or data)

    def health_check(self) -> ProviderOperationResult:
        ok, msg = self._email.test_connection()
        if not ok:
            return ProviderOperationResult(ok=False, error_code="authentication", message=msg)
        caps = self.capability_map()
        return ProviderOperationResult(
            ok=True,
            data={
                "capabilities": caps,
                "message": msg,
                "notes": "Use Domain Search / Email Finder / Verifier — not a standalone people database.",
            },
        )


def _discovered_to_hit(p: DiscoveredPerson, domain: str, now: datetime) -> ProviderPersonHit:
    status = normalize_email_status(p.verification_status, has_email=bool(p.email))
    return ProviderPersonHit(
        provider="hunter",
        provider_person_id=None,
        first_name=p.first_name,
        last_name=p.last_name,
        full_name=p.full_name,
        job_title=p.job_title,
        company_name=None,
        company_domain=domain,
        country=None,
        linkedin_url=p.linkedin_url,
        email=p.email,
        email_status=status,
        email_verification_status=status,
        source_url=p.source_url,
        raw_reference={"method": p.discovery_method},
        searched_at=now,
    )

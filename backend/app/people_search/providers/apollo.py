from __future__ import annotations

from datetime import datetime, timezone

from app.people_search.base import PeopleDataProvider, PeopleProviderCapabilities
from app.people_search.email_status import normalize_email_status
from app.people_search.providers.http_utils import ProviderHttpError, request_json
from app.people_search.role_titles import person_seniorities_for_apollo, person_titles_for_apollo
from app.people_search.types import (
    PersonSearchCriteria,
    ProviderOperationResult,
    ProviderPersonHit,
)

APOLLO_BASE = "https://api.apollo.io/api/v1"


class ApolloPeopleProvider(PeopleDataProvider):
    provider_id = "apollo"
    display_name = "Apollo.io"
    capabilities = PeopleProviderCapabilities(
        search_people=True,
        enrich_person=True,
        find_email=True,
        verify_email=False,
        account_usage=True,
    )

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json", "Cache-Control": "no-cache", "X-Api-Key": self.api_key}

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        params: dict = {
            "page": criteria.page,
            "per_page": min(max(criteria.per_page, 1), 100),
        }
        if criteria.job_titles:
            for i, title in enumerate(person_titles_for_apollo(criteria.job_titles)):
                params[f"person_titles[{i}]"] = title
            seniorities = person_seniorities_for_apollo(criteria.job_titles)
            for i, s in enumerate(seniorities):
                params[f"person_seniorities[{i}]"] = s
        if criteria.countries:
            for i, loc in enumerate(criteria.countries):
                params[f"person_locations[{i}]"] = loc
        if criteria.company_domains:
            for i, dom in enumerate(criteria.company_domains[:1000]):
                params[f"q_organization_domains_list[{i}]"] = dom.replace("www.", "")
        if criteria.query_text:
            params["q_keywords"] = criteria.query_text
        # Do not send organization_industry_tag_ids unless we have real Apollo tag IDs.
        try:
            data = request_json(
                "POST",
                f"{APOLLO_BASE}/mixed_people/api_search",
                headers=self._headers(),
                params=params,
            )
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message)
        people_raw = data.get("people") or data.get("contacts") or []
        hits: list[ProviderPersonHit] = []
        now = datetime.now(timezone.utc)
        for row in people_raw:
            org = row.get("organization") or {}
            hits.append(
                ProviderPersonHit(
                    provider=self.provider_id,
                    provider_person_id=str(row.get("id") or row.get("person_id") or "") or None,
                    first_name=row.get("first_name"),
                    last_name=row.get("last_name"),
                    full_name=row.get("name") or f"{row.get('first_name') or ''} {row.get('last_name') or ''}".strip(),
                    job_title=row.get("title"),
                    company_name=org.get("name") or row.get("organization_name"),
                    company_domain=org.get("primary_domain") or row.get("organization_domain"),
                    country=row.get("country") or org.get("country"),
                    linkedin_url=row.get("linkedin_url"),
                    email=None,
                    email_status="not_found",
                    source_url="https://docs.apollo.io/reference/people-api-search",
                    raw_reference={"apollo_id": row.get("id")},
                    searched_at=now,
                )
            )
        return ProviderOperationResult(
            ok=True,
            data=hits,
            credits_estimated=0.0,
            credits_used=0.0,
            message=f"Apollo search returned {len(hits)} people (People API Search: 0 credits per Apollo docs).",
        )

    def enrich_person(self, person: ProviderPersonHit) -> ProviderOperationResult:
        params: dict = {}
        if person.first_name:
            params["first_name"] = person.first_name
        if person.last_name:
            params["last_name"] = person.last_name
        if person.company_domain:
            params["domain"] = person.company_domain.replace("www.", "")
        if person.linkedin_url:
            params["linkedin_url"] = person.linkedin_url
        if person.provider_person_id:
            params["id"] = person.provider_person_id
        if len(params) < 2:
            return ProviderOperationResult(
                ok=False,
                error_code="invalid_parameters",
                message="Apollo enrichment needs name + domain, LinkedIn, or Apollo person id.",
            )
        try:
            data = request_json("POST", f"{APOLLO_BASE}/people/match", headers=self._headers(), params=params)
        except ProviderHttpError as exc:
            return ProviderOperationResult(
                ok=False,
                error_code=exc.code,
                message=exc.message,
                credits_estimated=1.0,
            )
        person_row = data.get("person") or {}
        if not person_row:
            confidence = data.get("match_confidence") or "none"
            return ProviderOperationResult(
                ok=True,
                data=None,
                message=f"Apollo match returned no person (match_confidence={confidence}).",
                credits_estimated=0.0,
                credits_used=0.0,
            )
        email = person_row.get("email")
        status = normalize_email_status(person_row.get("email_status"), has_email=bool(email))
        enriched = ProviderPersonHit(
            provider=self.provider_id,
            provider_person_id=str(person_row.get("id") or person.provider_person_id or "") or None,
            first_name=person_row.get("first_name") or person.first_name,
            last_name=person_row.get("last_name") or person.last_name,
            full_name=person_row.get("name") or person.full_name,
            job_title=person_row.get("title") or person.job_title,
            company_name=(person_row.get("organization") or {}).get("name") or person.company_name,
            company_domain=(person_row.get("organization") or {}).get("primary_domain") or person.company_domain,
            country=person_row.get("country") or person.country,
            linkedin_url=person_row.get("linkedin_url") or person.linkedin_url,
            email=email,
            email_status=status,
            email_verification_status=status if email else None,
            source_url="https://docs.apollo.io/reference/people-enrichment",
            raw_reference={
                "apollo_enriched": True,
                "match_confidence": data.get("match_confidence"),
            },
        )
        credits_used = 1.0 if email else 0.0
        return ProviderOperationResult(
            ok=True,
            data=enriched,
            credits_estimated=1.0,
            credits_used=credits_used,
            message="Apollo enrichment complete.",
        )

    def find_email(self, person: ProviderPersonHit, company_domain: str) -> ProviderOperationResult:
        return self.enrich_person(
            ProviderPersonHit(
                provider=person.provider,
                provider_person_id=person.provider_person_id,
                first_name=person.first_name,
                last_name=person.last_name,
                full_name=person.full_name,
                job_title=person.job_title,
                company_name=person.company_name,
                company_domain=company_domain or person.company_domain,
                country=person.country,
                linkedin_url=person.linkedin_url,
            )
        )

    def get_account_usage(self) -> ProviderOperationResult:
        try:
            data = request_json("GET", f"{APOLLO_BASE}/auth/health", headers=self._headers())
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message)
        return ProviderOperationResult(ok=True, data=data)

    def health_check(self) -> ProviderOperationResult:
        usage = self.get_account_usage()
        if usage.ok:
            return ProviderOperationResult(ok=True, data={"capabilities": self.capability_map(), "account": usage.data})
        return usage

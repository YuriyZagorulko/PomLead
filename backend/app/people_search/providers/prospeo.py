from __future__ import annotations

from datetime import datetime, timezone

from app.people_search.base import PeopleDataProvider, PeopleProviderCapabilities
from app.people_search.email_status import normalize_email_status
from app.people_search.providers.http_utils import ProviderHttpError, request_json
from app.people_search.prospeo_filters import build_prospeo_filters
from app.people_search.types import PersonSearchCriteria, ProviderOperationResult, ProviderPersonHit

PROSPEO_BASE = "https://api.prospeo.io"


class ProspeoPeopleProvider(PeopleDataProvider):
    provider_id = "prospeo"
    display_name = "Prospeo"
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
        return {"Content-Type": "application/json", "X-KEY": self.api_key}

    def search_people(self, criteria: PersonSearchCriteria) -> ProviderOperationResult:
        filters = build_prospeo_filters(criteria, free_tier=True)
        if not filters:
            return ProviderOperationResult(
                ok=False,
                error_code="invalid_parameters",
                message="Prospeo search needs job titles, countries, domains, or query text.",
            )
        body = {"page": criteria.page, "filters": filters}
        try:
            data = request_json("POST", f"{PROSPEO_BASE}/search-person", headers=self._headers(), json_body=body)
        except ProviderHttpError as exc:
            msg = exc.message
            if exc.http_status == 403:
                msg = "Prospeo API access forbidden — verify plan/API access on prospeo.io."
            elif exc.http_status == 404:
                msg = "Prospeo endpoint not found — check API docs and account access."
            return ProviderOperationResult(ok=False, error_code=exc.code, message=msg)
        if data.get("error"):
            code = data.get("error_code") or "provider_error"
            msg = data.get("filter_error") or data.get("message") or "Prospeo search failed"
            if code == "PLAN_REQUIRED":
                msg = f"Prospeo plan required for filter: {msg}"
            elif code == "INSUFFICIENT_CREDITS":
                msg = "Prospeo insufficient credits for search."
            return ProviderOperationResult(ok=False, error_code=code, message=msg)
        rows = data.get("results") or []
        hits: list[ProviderPersonHit] = []
        now = datetime.now(timezone.utc)
        for item in rows:
            row = item.get("person") if isinstance(item, dict) else {}
            company = item.get("company") if isinstance(item, dict) else {}
            if not row:
                continue
            hits.append(
                ProviderPersonHit(
                    provider=self.provider_id,
                    provider_person_id=str(row.get("person_id") or row.get("id") or "") or None,
                    first_name=row.get("first_name"),
                    last_name=row.get("last_name"),
                    full_name=row.get("full_name"),
                    job_title=row.get("current_job_title") or row.get("headline"),
                    company_name=company.get("name") or company.get("company_name"),
                    company_domain=company.get("website") or company.get("company_website"),
                    country=(row.get("location") or {}).get("country") if isinstance(row.get("location"), dict) else row.get("country"),
                    linkedin_url=row.get("linkedin_url"),
                    email=None,
                    email_status="not_found",
                    source_url="https://prospeo.io/api-docs/search-person",
                    raw_reference={"prospeo_person_id": row.get("person_id"), "free": data.get("free")},
                    searched_at=now,
                )
            )
        charged = 0.0 if data.get("free") else (1.0 if hits else 0.0)
        return ProviderOperationResult(
            ok=True,
            data=hits,
            credits_estimated=1.0,
            credits_used=charged,
            message=f"Prospeo returned {len(hits)} people (search: up to 1 credit/page with results).",
        )

    def enrich_person(self, person: ProviderPersonHit) -> ProviderOperationResult:
        payload: dict = {"data": {}}
        if person.provider_person_id:
            payload["data"]["person_id"] = person.provider_person_id
        elif person.linkedin_url:
            payload["data"]["linkedin_url"] = person.linkedin_url
        elif person.first_name and person.last_name and person.company_domain:
            payload["data"].update(
                {
                    "first_name": person.first_name,
                    "last_name": person.last_name,
                    "company_website": person.company_domain.replace("www.", ""),
                }
            )
        else:
            return ProviderOperationResult(
                ok=False,
                error_code="invalid_parameters",
                message="Prospeo enrichment requires person_id, LinkedIn, or name + company domain.",
            )
        try:
            data = request_json("POST", f"{PROSPEO_BASE}/enrich-person", headers=self._headers(), json_body=payload)
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message, credits_estimated=1.0)
        if data.get("error"):
            return ProviderOperationResult(
                ok=False,
                error_code=data.get("error_code") or "provider_error",
                message=str(data.get("message") or "Prospeo enrich failed"),
                credits_estimated=1.0,
            )
        row = data.get("person") or data.get("response", {}).get("person") or {}
        email_obj = row.get("email") if isinstance(row.get("email"), dict) else {}
        email = email_obj.get("email") if isinstance(email_obj, dict) else row.get("email")
        if isinstance(email, dict):
            email = email.get("email")
        enriched = ProviderPersonHit(
            provider=self.provider_id,
            provider_person_id=str(row.get("person_id") or person.provider_person_id or "") or None,
            first_name=row.get("first_name") or person.first_name,
            last_name=row.get("last_name") or person.last_name,
            full_name=row.get("full_name") or person.full_name,
            job_title=row.get("current_job_title") or person.job_title,
            company_name=person.company_name,
            company_domain=person.company_domain,
            country=person.country,
            linkedin_url=row.get("linkedin_url") or person.linkedin_url,
            email=email if isinstance(email, str) else None,
            email_status=normalize_email_status(
                email_obj.get("status") if isinstance(email_obj, dict) else None,
                has_email=bool(email),
            ),
            source_url="https://prospeo.io/api-docs/enrich-person",
        )
        return ProviderOperationResult(
            ok=True,
            data=enriched,
            credits_estimated=1.0,
            credits_used=1.0 if enriched.email else 0.0,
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
            data = request_json("GET", f"{PROSPEO_BASE}/account-information", headers=self._headers())
        except ProviderHttpError as exc:
            return ProviderOperationResult(ok=False, error_code=exc.code, message=exc.message)
        return ProviderOperationResult(ok=True, data=data.get("response") or data)

    def health_check(self) -> ProviderOperationResult:
        usage = self.get_account_usage()
        if usage.ok:
            return ProviderOperationResult(ok=True, data={"capabilities": self.capability_map(), "account": usage.data})
        if usage.error_code == "forbidden":
            usage.message = (usage.message or "") + " Prospeo may require a paid plan or approved API access."
        return usage

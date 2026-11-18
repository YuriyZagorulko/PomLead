from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from app.people_search.base import PeopleDataProvider
from app.people_search.dedupe import merge_hits, normalize_domain
from app.people_search.planner import plan_criteria_from_description
from app.people_search.prospeo_filters import prospeo_filter_warnings
from app.people_search.qualification import score_person_for_pomvix
from app.people_search.types import PersonSearchCriteria, ProviderPersonHit, ProviderSearchSlice, UnifiedPersonCandidate


class UnifiedPeopleSearchService:
    def __init__(self, providers: list[PeopleDataProvider]) -> None:
        self.providers = providers

    def build_criteria(self, **kwargs) -> PersonSearchCriteria:
        return plan_criteria_from_description(**kwargs)

    def filter_warnings(self, criteria: PersonSearchCriteria) -> list[str]:
        warnings = list(prospeo_filter_warnings(criteria, free_tier=True))
        if any(p.provider_id == "hunter" for p in self.providers) and not criteria.company_domains:
            warnings.append(
                "Hunter is selected but no company domains were provided — Hunter Domain Search will be skipped. "
                "Hunter can still be used after search via Email Finder (enrichment) when names and domains are known."
            )
        return warnings

    def search(
        self,
        criteria: PersonSearchCriteria,
        *,
        progress_callback: Callable[[str, str], None] | None = None,
    ) -> tuple[list[UnifiedPersonCandidate], list[ProviderSearchSlice]]:
        slices: list[ProviderSearchSlice] = []
        all_hits: list[ProviderPersonHit] = []

        def run_one(provider: PeopleDataProvider) -> ProviderSearchSlice:
            if progress_callback:
                progress_callback(provider.provider_id, "searching")

            if provider.provider_id == "hunter":
                domains = [normalize_domain(d) for d in criteria.company_domains if normalize_domain(d)]
                if not domains:
                    return ProviderSearchSlice(
                        provider="hunter",
                        ok=False,
                        skipped=True,
                        error_code="skipped",
                        message=(
                            "Hunter Domain Search skipped: provide company domains (e.g. vinted.com). "
                            "Hunter does not search CTOs by country alone."
                        ),
                        credits_used=0.0,
                        credits_estimated=0.0,
                        requests_count=0,
                    )

            result = provider.search_people(criteria)
            if not result.ok:
                return ProviderSearchSlice(
                    provider=provider.provider_id,
                    ok=False,
                    error_code=result.error_code,
                    message=result.message,
                    credits_used=float(result.credits_used or 0.0),
                    credits_estimated=result.credits_estimated,
                    requests_count=1,
                )
            hits = result.data or []
            req_count = 1
            if provider.provider_id == "hunter":
                req_count = len(
                    [normalize_domain(d) for d in criteria.company_domains if normalize_domain(d)]
                )
            return ProviderSearchSlice(
                provider=provider.provider_id,
                ok=True,
                people=list(hits),
                message=result.message,
                credits_used=float(result.credits_used or 0.0),
                credits_estimated=result.credits_estimated,
                requests_count=req_count,
            )

        with ThreadPoolExecutor(max_workers=min(4, len(self.providers) or 1)) as pool:
            futures = {pool.submit(run_one, p): p for p in self.providers}
            for fut in as_completed(futures):
                sl = fut.result()
                slices.append(sl)
                if sl.ok:
                    all_hits.extend(sl.people)
                if progress_callback:
                    progress_callback(sl.provider, "done" if sl.ok else ("skipped" if sl.skipped else "error"))

        merged = merge_hits(all_hits)
        target_roles = criteria.job_titles
        for person in merged:
            score, expl = score_person_for_pomvix(person, target_roles=target_roles, query_text=criteria.query_text)
            person.lead_score = score
            person.lead_score_explanation = expl
        merged.sort(key=lambda p: (p.lead_score or 0), reverse=True)
        return merged, slices

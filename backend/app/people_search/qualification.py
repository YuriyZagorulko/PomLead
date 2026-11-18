from __future__ import annotations

from app.email_enrichment.roles import compute_priority_score, normalize_role, role_matches_targets
from app.people_search.types import UnifiedPersonCandidate

_POMVIX_KEYWORDS = ("saas", "ai", "software", "mvp", "b2b", "platform", "product")


def score_person_for_pomvix(
    person: UnifiedPersonCandidate,
    *,
    target_roles: list[str],
    query_text: str | None = None,
) -> tuple[int, str]:
    title = person.job_title or ""
    norm = normalize_role(title)
    base_score, base_expl = compute_priority_score(
        normalized_role=norm,
        job_title=title,
        email=person.email,
        email_status=person.email_status,
        verification_status=person.email_verification_status,
        discovery_method=",".join(person.providers),
    )
    score = base_score
    parts = [base_expl] if base_expl else []
    if norm and role_matches_targets(norm, target_roles):
        score += 8
        parts.append("Target role match (+8)")
    else:
        score -= 5
        parts.append("Role not in target list (-5)")

    blob = " ".join(
        filter(
            None,
            [query_text or "", person.company_name or "", title, person.company_domain or ""],
        )
    ).lower()
    hits = sum(1 for kw in _POMVIX_KEYWORDS if kw in blob)
    if hits:
        score += min(12, hits * 3)
        parts.append(f"Company/query fit (+{min(12, hits * 3)})")

    if len(person.providers) > 1:
        score += 5
        parts.append("Corroborated by multiple providers (+5)")

    score = max(0, min(100, score))
    return score, "; ".join(parts)

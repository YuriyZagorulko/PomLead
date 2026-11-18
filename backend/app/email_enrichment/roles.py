from __future__ import annotations

import re

from app.core.enums import DEFAULT_TARGET_ROLES, NormalizedRole

ROLE_PATTERNS: list[tuple[NormalizedRole, re.Pattern[str]]] = [
    (NormalizedRole.COO, re.compile(r"\b(coo|chief operating officer)\b", re.I)),
    (NormalizedRole.CO_FOUNDER, re.compile(r"\bco[-\s]?founder\b", re.I)),
    (NormalizedRole.FOUNDER, re.compile(r"\bfounder\b", re.I)),
    (NormalizedRole.CEO, re.compile(r"\b(ceo|chief executive officer)\b", re.I)),
    (NormalizedRole.CTO, re.compile(r"\b(cto|chief technology officer)\b", re.I)),
    (NormalizedRole.CPO, re.compile(r"\b(cpo|chief product officer)\b", re.I)),
    (NormalizedRole.VP_ENGINEERING, re.compile(r"\bvp\b.*\b(engineering|technology)\b", re.I)),
    (NormalizedRole.HEAD_OF_ENGINEERING, re.compile(r"\bhead of (engineering|technology)\b", re.I)),
    (NormalizedRole.VP_PRODUCT, re.compile(r"\bvp\b.*\bproduct\b", re.I)),
    (NormalizedRole.HEAD_OF_PRODUCT, re.compile(r"\bhead of product\b", re.I)),
    (NormalizedRole.MANAGING_DIRECTOR, re.compile(r"\bmanaging director\b", re.I)),
]


def normalize_role(title: str | None) -> NormalizedRole:
    if not title:
        return NormalizedRole.OTHER
    for role, pattern in ROLE_PATTERNS:
        if pattern.search(title):
            return role
    return NormalizedRole.OTHER


def role_matches_targets(normalized: NormalizedRole, targets: list[str]) -> bool:
    if not targets:
        targets = [r.value for r in DEFAULT_TARGET_ROLES]
    return normalized.value in targets or (normalized == NormalizedRole.OTHER and "other" in targets)


def split_name(full_name: str) -> tuple[str | None, str | None]:
    parts = full_name.strip().split()
    if not parts:
        return None, None
    if len(parts) == 1:
        return parts[0], None
    return parts[0], " ".join(parts[1:])


def compute_priority_score(
    *,
    normalized_role: NormalizedRole,
    email_status: str,
    verification_status: str | None,
    discovery_method: str,
    email: str | None = None,
    job_title: str | None = None,
    company_size: str | None = None,
) -> tuple[int, str]:
    score = 0
    parts: list[str] = []
    parts.append("Heuristic score — not a guarantee of lead quality.")

    role_weights = {
        NormalizedRole.FOUNDER: 32,
        NormalizedRole.CO_FOUNDER: 30,
        NormalizedRole.CEO: 28,
        NormalizedRole.CTO: 26,
        NormalizedRole.CPO: 22,
        NormalizedRole.HEAD_OF_ENGINEERING: 24,
        NormalizedRole.VP_ENGINEERING: 20,
        NormalizedRole.HEAD_OF_PRODUCT: 14,
        NormalizedRole.VP_PRODUCT: 12,
        NormalizedRole.MANAGING_DIRECTOR: 10,
        NormalizedRole.OTHER: 4,
    }
    rw = role_weights.get(normalized_role, 4)
    score += rw
    parts.append(f"Role {normalized_role.value} (+{rw})")

    from app.email_enrichment.email_selection import is_generic_email, is_generic_title

    if email and is_generic_email(email):
        score -= 35
        parts.append("Generic mailbox address (-35)")
    if is_generic_title(job_title):
        score -= 20
        parts.append("Sales/support-style title (-20)")

    size = (company_size or "").lower()
    if size and any(x in size for x in ("1-10", "11-50", "startup", "small")):
        if normalized_role in (NormalizedRole.FOUNDER, NormalizedRole.CO_FOUNDER, NormalizedRole.CEO):
            score += 10
            parts.append("Small company — founder/CEO boost (+10)")
    elif size and any(x in size for x in ("1000", "enterprise", "500+")):
        if normalized_role in (NormalizedRole.CTO, NormalizedRole.HEAD_OF_ENGINEERING, NormalizedRole.VP_ENGINEERING):
            score += 8
            parts.append("Larger company — engineering leadership boost (+8)")

    if verification_status == "valid":
        score += 22
        parts.append("Verification: valid (+22)")
    elif verification_status == "invalid":
        score -= 30
        parts.append("Verification: invalid (-30)")
    elif verification_status in ("catch_all", "accept_all", "risky"):
        score += 5
        parts.append(f"Verification: {verification_status} (+5)")
    elif verification_status == "unknown":
        parts.append("Verification: unknown (no bonus)")

    if discovery_method == "hunter_email_finder":
        score += 12
        parts.append("Hunter Email Finder (+12)")
    elif discovery_method == "public_website" and email and not is_generic_email(email):
        score += 14
        parts.append("Public website named contact (+14)")
    elif discovery_method == "hunter_domain_search":
        score += 8
        parts.append("Hunter domain search (+8)")

    if email_status == "inferred":
        score += 2
        parts.append("Inferred email (+2)")

    score = max(0, min(100, score))
    return score, "; ".join(parts)


def make_person_key(company_id: int, first_name: str | None, last_name: str | None) -> str | None:
    if not first_name or not last_name:
        return None
    return f"{company_id}:{first_name.strip().lower()}:{last_name.strip().lower()}"

from __future__ import annotations

import re

GENERIC_LOCAL_PARTS = frozenset(
    {
        "info",
        "hello",
        "contact",
        "sales",
        "support",
        "help",
        "team",
        "admin",
        "office",
        "enquiries",
        "inquiries",
        "marketing",
        "hr",
        "jobs",
        "careers",
        "press",
        "billing",
        "accounts",
    }
)

GENERIC_ROLE_PATTERNS = [
    re.compile(r"\bsales\b", re.I),
    re.compile(r"\bsupport\b", re.I),
    re.compile(r"\bcustomer success\b", re.I),
    re.compile(r"\bgeneral\b", re.I),
]


def is_generic_email(email: str | None) -> bool:
    if not email or "@" not in email:
        return True
    local = email.split("@", 1)[0].lower()
    if local in GENERIC_LOCAL_PARTS:
        return True
    if any(ch.isdigit() for ch in local) and len(local) < 4:
        return True
    return False


def is_generic_title(title: str | None) -> bool:
    if not title:
        return False
    return any(p.search(title) for p in GENERIC_ROLE_PATTERNS)


def rank_email_candidate(
    *,
    email: str,
    normalized_role_value: str,
    verification_status: str | None,
    discovery_method: str,
    has_name: bool,
) -> tuple[int, str]:
    """Higher is better. Returns score and short reason."""
    score = 0
    reasons: list[str] = []
    if is_generic_email(email):
        score -= 40
        reasons.append("generic mailbox (-40)")
    else:
        score += 10
        reasons.append("named mailbox (+10)")
    if verification_status == "valid":
        score += 30
        reasons.append("verified valid (+30)")
    elif verification_status in ("invalid",):
        score -= 50
        reasons.append("verified invalid (-50)")
    elif verification_status in ("catch_all", "accept_all", "risky"):
        score += 5
        reasons.append(f"verification {verification_status} (+5)")
    if discovery_method == "hunter_email_finder" and has_name:
        score += 15
        reasons.append("Hunter Email Finder with name (+15)")
    elif discovery_method == "public_website" and has_name and not is_generic_email(email):
        score += 12
        reasons.append("public site named contact (+12)")
    if normalized_role_value in ("founder", "co_founder", "ceo", "cto", "head_of_engineering"):
        score += 8
        reasons.append("target role (+8)")
    return score, "; ".join(reasons)


def pick_preferred_email(candidates: list[dict]) -> int:
    """Return index of best candidate dict with keys email, role, verification_status, method, has_name."""
    if not candidates:
        return -1
    scored = [
        (
            rank_email_candidate(
                email=c["email"],
                normalized_role_value=c.get("role", "other"),
                verification_status=c.get("verification_status"),
                discovery_method=c.get("method", ""),
                has_name=c.get("has_name", False),
            )[0],
            i,
        )
        for i, c in enumerate(candidates)
    ]
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1]

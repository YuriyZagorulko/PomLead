from __future__ import annotations

GENERIC_LOCAL_PARTS = frozenset(
    {
        "info",
        "hello",
        "contact",
        "support",
        "sales",
        "admin",
        "office",
        "team",
        "hr",
        "jobs",
        "careers",
        "marketing",
        "press",
    }
)


def normalize_email_status(raw: str | None, *, has_email: bool = False) -> str:
    if not has_email and not raw:
        return "not_found"
    if not raw:
        return "unknown"
    s = raw.strip().lower().replace("-", "_")
    mapping = {
        "valid": "valid",
        "verified": "verified",
        "accept_all": "accept_all",
        "catch_all": "accept_all",
        "risky": "risky",
        "invalid": "invalid",
        "disposable": "invalid",
        "webmail": "risky",
        "unknown": "unknown",
        "not_found": "not_found",
        "provider_discovered": "unknown",
        "found": "unknown",
    }
    return mapping.get(s, s if s in mapping.values() else "unknown")


def is_generic_email(email: str | None) -> bool:
    if not email or "@" not in email:
        return False
    local = email.split("@", 1)[0].lower()
    return local in GENERIC_LOCAL_PARTS

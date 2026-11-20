"""Format checks for CRM fields.

An email that matches the format is not treated as a confirmed address.
Confirmation is stored separately on ``data_status``.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from urllib.parse import urlparse

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATA_STATUSES = {"confirmed", "unconfirmed"}
IDENTIFICATION_STATUSES = {"confirmed", "probable", "anonymous", "not_a_client"}
EMAIL_VERIFICATION_STATUSES = {"valid", "invalid", "catch_all", "unknown", "not_found"}
EMAIL_WITH_ADDRESS = {"valid", "invalid", "catch_all", "unknown"}
PROVENANCE_KEYS = {"source", "source_url", "checked_at", "confidence"}
LOOKUP_KINDS = {"company_type", "industry", "project_type", "project_status"}


def clean_text(value: object | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_data_status(value: object | None, *, default: str = "unconfirmed") -> str:
    text = clean_text(value) or default
    status = text.casefold()
    if status not in DATA_STATUSES:
        raise ValueError("data_status must be confirmed or unconfirmed")
    return status


def parse_identification_status(value: object | None, *, default: str = "anonymous") -> str:
    text = clean_text(value) or default
    status = text.casefold()
    if status not in IDENTIFICATION_STATUSES:
        raise ValueError("identification_status must be confirmed, probable, anonymous, or not_a_client")
    return status


def parse_email_verification(value: object | None, *, default: str = "unknown") -> str:
    text = (clean_text(value) or default).casefold().replace("-", "_")
    if text == "catchall":
        text = "catch_all"
    if text not in EMAIL_VERIFICATION_STATUSES:
        raise ValueError("email status must be valid, invalid, catch_all, unknown, or not_found")
    return text


def pair_email_status(email: str | None, status: str | None, *, status_was_set: bool) -> tuple[str | None, str]:
    """Keep an address and its verification status together.

    A stored address defaults to unknown, never valid. An empty address is not_found.
    """
    if email is None:
        if not status_was_set or parse_email_verification(status, default="not_found") == "not_found":
            return None, "not_found"
        raise ValueError("Email status must be not_found when no address is stored")
    chosen = parse_email_verification(status, default="unknown") if status_was_set else "unknown"
    if chosen not in EMAIL_WITH_ADDRESS:
        raise ValueError("not_found cannot be stored together with an email address")
    return email, chosen


def parse_provenance(value: object | None) -> dict | None:
    """Field provenance already reserved on the record.

    Shape: {"field": {"source", "source_url", "checked_at", "confidence"}}.
    checked_at is the source date. This is not a second provenance store.
    """
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("provenance must be an object keyed by field name")
    cleaned: dict[str, dict[str, str]] = {}
    for field, entry in value.items():
        name = clean_text(field)
        if not name:
            continue
        if not isinstance(entry, dict):
            raise ValueError(f"provenance for {name} must be an object")
        unknown = set(entry) - PROVENANCE_KEYS
        if unknown:
            raise ValueError(f"provenance for {name} has unsupported keys: {', '.join(sorted(unknown))}")
        item: dict[str, str] = {}
        for key in ("source", "source_url", "checked_at", "confidence"):
            text = clean_text(entry.get(key))
            if text:
                item[key] = text[:2000]
        if item:
            cleaned[name[:64]] = item
    return cleaned or None


def parse_email(value: object | None) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    if not EMAIL_RE.match(text):
        raise ValueError(f"Invalid email format: {text}")
    return text.casefold()


def normalize_emails(primary: object | None, additional: list[object] | None) -> tuple[str | None, list[str]]:
    primary_email = parse_email(primary)
    extras: list[str] = []
    seen: set[str] = set()
    if primary_email:
        seen.add(primary_email)
    for item in additional or []:
        email = parse_email(item)
        if email is None or email in seen:
            continue
        extras.append(email)
        seen.add(email)
    return primary_email, extras


def parse_http_url(value: object | None) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    return text


def parse_year(value: object | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        year = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("founded_year must be a year") from exc
    if year < 1800 or year > 2100:
        raise ValueError("founded_year must be between 1800 and 2100")
    return year


def parse_employee_count(value: object | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        count = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("employee_count must be a whole number") from exc
    if count < 0:
        raise ValueError("employee_count cannot be negative")
    return count


def parse_iso_date(value: object | None) -> date | None:
    text = clean_text(value)
    if text is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("Date must use YYYY-MM-DD") from exc


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    return (slug or "value")[:128]


def dump_json(value: object | None) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def load_json_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def load_json_object(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def split_multi(value: object | None) -> list[str]:
    text = clean_text(value)
    if text is None:
        return []
    return [part.strip() for part in text.split(";") if part.strip()]


def dedupe_key(*parts: object) -> str:
    return "\x1f".join("" if part is None else str(part).strip().casefold() for part in parts)

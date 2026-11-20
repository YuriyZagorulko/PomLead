"""Guards for enrichment. Canonical CRM fields are not written here."""

from __future__ import annotations

import ipaddress
import json
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import HTTPException

from app.models.crm_foundation import CrmCompany, CrmPerson

PUBLIC_COMPANY_FIELDS = (
    "website",
    "normalized_domain",
    "country",
    "city",
    "industry",
    "employee_range",
    "employee_count",
    "business_activity",
    "technologies",
    "linkedin_url",
    "description",
    "general_email",
    "proposed_person",
)
PUBLIC_PERSON_FIELDS = (
    "first_name",
    "last_name",
    "full_name",
    "job_title",
    "linkedin_url",
    "phone",
    "country",
    "city",
    "primary_email",
    "company_person_job_title",
    "company_person_is_current",
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def load_json(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def current_field_value(record: CrmCompany | CrmPerson, field_name: str) -> str | None:
    if field_name == "technologies":
        raw = getattr(record, "technologies_json", None)
        return raw or None
    if field_name == "industry":
        industry = getattr(record, "industry", None)
        return industry.name if industry is not None else None
    if field_name in {"proposed_person", "company_person_job_title", "company_person_is_current"}:
        return None
    value = getattr(record, field_name, None)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def field_is_protected(record: CrmCompany | CrmPerson, field_name: str) -> bool:
    """A filled field is protected when the record was reviewed or its provenance says confirmed."""
    if current_field_value(record, field_name) is None:
        return False
    if getattr(record, "data_status", None) == "confirmed":
        return True
    entry = load_json(getattr(record, "provenance_json", None)).get(field_name) or {}
    if isinstance(entry, dict) and str(entry.get("confidence") or "").casefold() == "confirmed":
        return True
    return False


def assert_public_http_url(url: str) -> str:
    """Reject non-public hosts before a tool fetches a page."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(status_code=422, detail="Source URL must be an http(s) address")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "metadata.google.internal"} or host.endswith(".local") or host.endswith(".internal"):
        raise HTTPException(status_code=422, detail="Source URL is not a public address")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, None)}
    except socket.gaierror as exc:
        raise HTTPException(status_code=422, detail="Source URL host did not resolve") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise HTTPException(status_code=422, detail="Source URL resolves to a non-public address")
    return url

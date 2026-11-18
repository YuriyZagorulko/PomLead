from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enrichment import ContactDiscoveryResult, ContactEmail, EmailVerificationHistory, ProviderApiCall

FINDER_REUSE_DAYS = 14
VERIFICATION_REUSE_DAYS = 30
DOMAIN_SEARCH_REUSE_DAYS = 7


def log_api_call(
    session: Session,
    *,
    company_id: int | None,
    provider: str,
    operation: str,
    domain: str | None = None,
    person_key: str | None = None,
    email: str | None = None,
    success: bool,
    error_type: str | None = None,
    error_message: str | None = None,
    reused: bool = False,
) -> None:
    session.add(
        ProviderApiCall(
            company_id=company_id,
            provider=provider,
            operation=operation,
            domain=domain,
            person_key=person_key,
            email=email,
            success=success,
            error_type=error_type,
            error_message=(error_message or "")[:2000] or None,
            reused=reused,
        )
    )


def recent_finder_success(
    session: Session, *, domain: str, person_key: str, force_refresh: bool
) -> ContactDiscoveryResult | None:
    if force_refresh:
        return None
    since = datetime.now(timezone.utc) - timedelta(days=FINDER_REUSE_DAYS)
    row = session.execute(
        select(ContactDiscoveryResult)
        .where(
            ContactDiscoveryResult.person_key == person_key,
            ContactDiscoveryResult.discovery_method == "hunter_email_finder",
            ContactDiscoveryResult.email.isnot(None),
            ContactDiscoveryResult.discovered_at >= since,
        )
        .order_by(ContactDiscoveryResult.discovered_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return row


def recent_domain_search_done(session: Session, domain: str, force_refresh: bool) -> bool:
    if force_refresh:
        return False
    since = datetime.now(timezone.utc) - timedelta(days=DOMAIN_SEARCH_REUSE_DAYS)
    row = session.execute(
        select(ProviderApiCall)
        .where(
            ProviderApiCall.provider == "hunter",
            ProviderApiCall.operation == "domain_search",
            ProviderApiCall.domain == domain,
            ProviderApiCall.success.is_(True),
            ProviderApiCall.reused.is_(False),
            ProviderApiCall.created_at >= since,
        )
        .limit(1)
    ).scalar_one_or_none()
    return row is not None


def get_stale_verification(
    session: Session, email: str, force_refresh: bool
) -> tuple[str | None, int | None, datetime | None] | None:
    """Return cached verification if fresh enough."""
    if force_refresh:
        return None
    since = datetime.now(timezone.utc) - timedelta(days=VERIFICATION_REUSE_DAYS)
    hist = session.execute(
        select(EmailVerificationHistory)
        .where(EmailVerificationHistory.email == email.lower(), EmailVerificationHistory.verified_at >= since)
        .order_by(EmailVerificationHistory.verified_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if hist:
        return hist.status, hist.score, hist.verified_at
    ce = session.execute(
        select(ContactEmail).where(
            ContactEmail.email == email.lower(),
            ContactEmail.last_verification_date.isnot(None),
            ContactEmail.last_verification_date >= since,
        )
    ).scalar_one_or_none()
    if ce:
        return ce.verification_status, ce.verification_score, ce.last_verification_date
    return None

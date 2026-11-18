from __future__ import annotations

import json
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import IntegrationKind
from app.core.secrets import decrypt_secrets
from app.email_enrichment.providers.base import EmailDiscoveryProvider
from app.email_enrichment.providers.hunter import HunterProvider, MockHunterProvider
from app.models import IntegrationSetting


def get_hunter_provider(session: Session) -> EmailDiscoveryProvider:
    use_mock = os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes")
    row = session.execute(
        select(IntegrationSetting).where(IntegrationSetting.kind == IntegrationKind.HUNTER.value)
    ).scalar_one_or_none()
    if row and row.config_json:
        cfg = json.loads(row.config_json)
        if cfg.get("use_mock"):
            use_mock = True
    if use_mock:
        return MockHunterProvider()
    if not row or not row.enabled:
        raise RuntimeError("Hunter integration is disabled. Enable it in Settings or set POMLEAD_MOCK_PROVIDERS=1 for mock mode.")
    secrets = decrypt_secrets(row.encrypted_secrets)
    key = secrets.get("api_key")
    if not key:
        raise RuntimeError("Hunter API key not configured.")
    return HunterProvider(key)


def get_verifier_provider(session: Session) -> EmailDiscoveryProvider:
    """Reuse Hunter verifier or dedicated email_verification integration."""
    row = session.execute(
        select(IntegrationSetting).where(
            IntegrationSetting.kind == IntegrationKind.EMAIL_VERIFICATION.value
        )
    ).scalar_one_or_none()
    if row and row.enabled and decrypt_secrets(row.encrypted_secrets).get("api_key"):
        return HunterProvider(decrypt_secrets(row.encrypted_secrets)["api_key"])
    return get_hunter_provider(session)


def provider_capabilities(provider: EmailDiscoveryProvider) -> dict[str, bool]:
    c = provider.capabilities
    return {
        "domain_search": c.domain_search,
        "person_search": c.person_search,
        "email_finder": c.email_finder,
        "email_verification": c.email_verification,
    }

from __future__ import annotations

import json
import os
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import IntegrationKind
from app.core.secrets import decrypt_secrets
from app.email_enrichment.factory import get_hunter_provider
from app.email_enrichment.providers.hunter import MockHunterProvider
from app.models import IntegrationSetting
from app.people_search.base import PeopleDataProvider
from app.people_search.providers.apollo import ApolloPeopleProvider
from app.people_search.providers.hunter import HunterEmailProvider
from app.people_search.providers.mocks import MockApolloPeopleProvider, MockProspeoPeopleProvider, MockSnovPeopleProvider
from app.people_search.providers.prospeo import ProspeoPeopleProvider
from app.people_search.providers.snov import SnovPeopleProvider

PEOPLE_PROVIDER_IDS = ("apollo", "prospeo", "hunter", "snov")

_KIND_MAP = {
    "apollo": IntegrationKind.APOLLO,
    "prospeo": IntegrationKind.PROSPEO,
    "hunter": IntegrationKind.HUNTER,
    "snov": IntegrationKind.SNOV,
}


def _use_mock(session: Session) -> bool:
    if os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes"):
        return True
    for kind in _KIND_MAP.values():
        row = session.execute(select(IntegrationSetting).where(IntegrationSetting.kind == kind.value)).scalar_one_or_none()
        if row and row.config_json:
            cfg = json.loads(row.config_json)
            if cfg.get("use_mock"):
                return True
    return False


def get_people_provider(session: Session, provider_id: str) -> PeopleDataProvider | None:
    provider_id = provider_id.lower()
    if provider_id not in PEOPLE_PROVIDER_IDS:
        return None
    if _use_mock(session):
        if provider_id == "apollo":
            return MockApolloPeopleProvider()
        if provider_id == "prospeo":
            return MockProspeoPeopleProvider()
        if provider_id == "hunter":
            backend = MockHunterProvider()
            return HunterEmailProvider.from_backend(backend)
        if provider_id == "snov":
            return MockSnovPeopleProvider()
    kind = _KIND_MAP[provider_id]
    row = session.execute(select(IntegrationSetting).where(IntegrationSetting.kind == kind.value)).scalar_one_or_none()
    if not row or not row.enabled:
        return None
    secrets = decrypt_secrets(row.encrypted_secrets)
    if provider_id == "apollo":
        key = secrets.get("api_key")
        return ApolloPeopleProvider(key) if key else None
    if provider_id == "prospeo":
        key = secrets.get("api_key")
        return ProspeoPeopleProvider(key) if key else None
    if provider_id == "hunter":
        try:
            backend = get_hunter_provider(session)
        except RuntimeError:
            return None
        return HunterEmailProvider.from_backend(backend)
    if provider_id == "snov":
        cid = secrets.get("client_id")
        csec = secrets.get("client_secret")
        return SnovPeopleProvider(cid, csec) if cid and csec else None
    return None


def list_available_people_providers(session: Session, selected: Iterable[str] | None = None) -> list[PeopleDataProvider]:
    ids = list(selected) if selected else list(PEOPLE_PROVIDER_IDS)
    out: list[PeopleDataProvider] = []
    for pid in ids:
        p = get_people_provider(session, pid)
        if p:
            out.append(p)
    return out


def provider_status(session: Session, provider_id: str) -> dict:
    kind = _KIND_MAP.get(provider_id)
    row = (
        session.execute(select(IntegrationSetting).where(IntegrationSetting.kind == kind.value)).scalar_one_or_none()
        if kind
        else None
    )
    cfg = json.loads(row.config_json) if row and row.config_json else {}
    provider = get_people_provider(session, provider_id)
    caps = provider.capability_map() if provider else {}
    health = provider.health_check() if provider else None
    return {
        "provider": provider_id,
        "enabled": bool(row and row.enabled),
        "configured": bool(row and any(decrypt_secrets(row.encrypted_secrets).values())),
        "has_secrets": bool(row and any(decrypt_secrets(row.encrypted_secrets).values())),
        "capabilities": caps,
        "last_test_status": row.last_test_status if row else None,
        "last_test_message": row.last_test_message if row else None,
        "config": {k: v for k, v in cfg.items() if k not in ("secret",)},
        "health_ok": bool(health and health.ok) if health else False,
        "health_message": health.message if health else "Provider not available",
        "usage": health.data if health and health.ok else None,
    }

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.providers.base import ProviderConfigContext
from app.ai.providers.claude_code_provider import ClaudeCodeSettings
from app.ai.providers.errors import AIProviderError
from app.ai.providers.factory import AIProviderFactory
from app.core.ai_enums import AI_PROVIDER_LABELS, AI_PROVIDER_RUNTIME, AIProviderKind
from app.core.secrets import decrypt_secrets, encrypt_secrets, mask_secret
from app.models.ai import AIProviderConfiguration, AIProviderSetting
from app.schemas.ai_configurations import (
    AIActiveConfigurationResponse,
    AIConfigurationCreate,
    AIConfigurationPublic,
    AIConfigurationTestResult,
    AIConfigurationUpdate,
    AIModelListResponse,
    AIModelOption,
    ProviderCatalogItem,
)


def _mock_mode() -> bool:
    return os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes")


_MODEL_LIST_CACHE: dict[int, tuple[float, AIModelListResponse]] = {}
_MODEL_LIST_CACHE_TTL_SEC = int(os.getenv("CURSOR_MODEL_CACHE_TTL_SEC", "120"))


def _invalidate_model_list_cache(config_id: int | None = None) -> None:
    if config_id is None:
        _MODEL_LIST_CACHE.clear()
        return
    _MODEL_LIST_CACHE.pop(config_id, None)


def _parse_config(raw: str | None) -> dict[str, Any]:
    return json.loads(raw) if raw else {}


def _config_ctx(config: dict) -> ProviderConfigContext:
    return ProviderConfigContext(
        model_id=config.get("model_id"),
        custom_model_id=config.get("custom_model_id"),
        use_custom_model=bool(config.get("use_custom_model")),
    )


def _connection_status(row: AIProviderConfiguration) -> str:
    if row.last_test_status == "ok" or row.last_test_status == "connected":
        return "connected"
    if row.last_test_status in ("error", "failed"):
        return "failed"
    if row.last_test_status:
        return row.last_test_status
    return "not_tested"


async def _get_singleton(session: AsyncSession) -> AIProviderSetting:
    result = await session.execute(select(AIProviderSetting).limit(1))
    row = result.scalar_one_or_none()
    if not row:
        row = AIProviderSetting(active_configuration_id=None)
        session.add(row)
        await session.flush()
    return row


def _to_public(
    row: AIProviderConfiguration,
    *,
    active_id: int | None,
) -> AIConfigurationPublic:
    kind = AIProviderKind(row.provider_type)
    config = _parse_config(row.config_json)
    secrets = decrypt_secrets(row.encrypted_secrets)
    api_key = secrets.get("api_key")
    ctx = _config_ctx(config)
    return AIConfigurationPublic(
        id=row.id,
        name=row.name,
        provider_type=kind,
        provider_label=AI_PROVIDER_LABELS[kind],
        runtime=AI_PROVIDER_RUNTIME[kind],
        model_id=config.get("model_id"),
        custom_model_id=config.get("custom_model_id"),
        use_custom_model=bool(config.get("use_custom_model")),
        effective_model=ctx.effective_model(),
        masked_api_key=mask_secret(api_key),
        has_api_key=bool(api_key),
        enabled=row.enabled,
        is_active=active_id == row.id,
        connection_status=_connection_status(row),
        last_test_status=row.last_test_status,
        last_test_message=row.last_test_message,
        last_tested_at=row.last_tested_at,
        mock_mode=_mock_mode(),
        **_claude_public(kind, config),
    )


def _claude_public(kind: AIProviderKind, config: dict) -> dict:
    if kind != AIProviderKind.CLAUDE_CODE:
        return {}
    settings = ClaudeCodeSettings.from_config(config)
    return {
        "claude_auth_mode": settings.auth_mode,
        "timeout_sec": settings.timeout_sec,
        "max_budget_usd": settings.max_budget_usd,
    }


def _apply_claude_fields(config: dict, data) -> None:
    """Store Claude Code settings; an explicit max_budget_usd of 0 clears the limit."""
    if data.claude_auth_mode is not None:
        config["claude_auth_mode"] = data.claude_auth_mode
    if data.timeout_sec is not None:
        config["timeout_sec"] = data.timeout_sec
    if data.max_budget_usd is not None:
        config["max_budget_usd"] = data.max_budget_usd or None


def _needs_api_key(kind: AIProviderKind, config: dict) -> bool:
    if kind == AIProviderKind.CURSOR:
        return False
    if kind == AIProviderKind.CLAUDE_CODE:
        return ClaudeCodeSettings.from_config(config).auth_mode == "api_key"
    return True


async def provider_catalog() -> list[ProviderCatalogItem]:
    return [
        ProviderCatalogItem(
            provider_type=e.provider_type,
            label=e.label,
            description=e.description,
            runtime=e.runtime,
            supports_live_models=True,
            test_warning=e.test_warning,
        )
        for e in AIProviderFactory.catalog()
    ]


async def list_configurations(session: AsyncSession) -> list[AIConfigurationPublic]:
    singleton = await _get_singleton(session)
    result = await session.execute(
        select(AIProviderConfiguration).order_by(AIProviderConfiguration.created_at.desc())
    )
    return [_to_public(r, active_id=singleton.active_configuration_id) for r in result.scalars().all()]


async def get_active(session: AsyncSession) -> AIActiveConfigurationResponse:
    singleton = await _get_singleton(session)
    if not singleton.active_configuration_id:
        return AIActiveConfigurationResponse(active=None)
    row = await session.get(AIProviderConfiguration, singleton.active_configuration_id)
    if not row:
        singleton.active_configuration_id = None
        return AIActiveConfigurationResponse(active=None)
    return AIActiveConfigurationResponse(
        active=_to_public(row, active_id=singleton.active_configuration_id)
    )


async def create_configuration(
    session: AsyncSession, data: AIConfigurationCreate
) -> AIConfigurationPublic:
    config = {
        "model_id": data.model_id,
        "custom_model_id": data.custom_model_id,
        "use_custom_model": data.use_custom_model,
    }
    if data.provider_type == AIProviderKind.CLAUDE_CODE:
        _apply_claude_fields(config, data)
    secrets: dict[str, str] = {}
    if data.api_key and data.api_key.strip():
        secrets["api_key"] = data.api_key.strip()
    elif not _mock_mode() and _needs_api_key(data.provider_type, config):
        raise HTTPException(status_code=400, detail="API key is required")

    row = AIProviderConfiguration(
        name=data.name.strip(),
        provider_type=data.provider_type.value,
        config_json=json.dumps(config),
        encrypted_secrets=encrypt_secrets(secrets) if secrets else None,
        enabled=True,
    )
    ctx = _config_ctx(config)
    effective = ctx.effective_model()
    if effective:
        try:
            impl = AIProviderFactory.create(data.provider_type, secrets.get("api_key", ""), config)
            ok, err = impl.validate_model_id(effective)
        except AIProviderError:
            ok, err = True, None
        if not ok and err:
            raise HTTPException(status_code=400, detail=err)
    session.add(row)
    await session.flush()
    singleton = await _get_singleton(session)
    return _to_public(row, active_id=singleton.active_configuration_id)


async def update_configuration(
    session: AsyncSession, config_id: int, data: AIConfigurationUpdate
) -> AIConfigurationPublic:
    row = await session.get(AIProviderConfiguration, config_id)
    if not row:
        raise HTTPException(status_code=404, detail="Configuration not found")
    config = _parse_config(row.config_json)
    if data.name is not None:
        row.name = data.name.strip()
    if data.model_id is not None:
        config["model_id"] = data.model_id.strip() if data.model_id else None
    if data.custom_model_id is not None:
        config["custom_model_id"] = data.custom_model_id.strip() if data.custom_model_id else None
    if data.use_custom_model is not None:
        config["use_custom_model"] = data.use_custom_model
    if data.enabled is not None:
        row.enabled = data.enabled
    if data.api_key is not None and data.api_key.strip():
        current = decrypt_secrets(row.encrypted_secrets)
        current["api_key"] = data.api_key.strip()
        row.encrypted_secrets = encrypt_secrets(current)
    if AIProviderKind(row.provider_type) == AIProviderKind.CLAUDE_CODE:
        _apply_claude_fields(config, data)
        if not _mock_mode() and _needs_api_key(AIProviderKind.CLAUDE_CODE, config) and not _get_api_key(row):
            raise HTTPException(status_code=400, detail="API key mode needs an Anthropic API key")

    ctx = _config_ctx(config)
    effective = ctx.effective_model()
    if effective:
        secrets = decrypt_secrets(row.encrypted_secrets)
        try:
            impl = AIProviderFactory.create(AIProviderKind(row.provider_type), secrets.get("api_key", ""), config)
            ok, err = impl.validate_model_id(effective)
        except AIProviderError:
            ok, err = True, None
        if not ok and err:
            raise HTTPException(status_code=400, detail=err)

    row.config_json = json.dumps(config)
    await session.flush()
    _invalidate_model_list_cache(config_id)
    singleton = await _get_singleton(session)
    return _to_public(row, active_id=singleton.active_configuration_id)


async def delete_configuration(session: AsyncSession, config_id: int) -> None:
    row = await session.get(AIProviderConfiguration, config_id)
    if not row:
        raise HTTPException(status_code=404, detail="Configuration not found")
    singleton = await _get_singleton(session)
    if singleton.active_configuration_id == config_id:
        singleton.active_configuration_id = None
    _invalidate_model_list_cache(config_id)
    await session.delete(row)


async def set_active_configuration(session: AsyncSession, config_id: int) -> AIConfigurationPublic:
    row = await session.get(AIProviderConfiguration, config_id)
    if not row:
        raise HTTPException(status_code=404, detail="Configuration not found")
    if not row.enabled:
        raise HTTPException(status_code=400, detail="Enable the configuration before activating it")
    singleton = await _get_singleton(session)
    singleton.active_configuration_id = config_id
    await session.flush()
    return _to_public(row, active_id=config_id)


def _get_api_key(row: AIProviderConfiguration) -> str:
    secrets = decrypt_secrets(row.encrypted_secrets)
    return secrets.get("api_key") or ""


async def test_configuration(session: AsyncSession, config_id: int) -> AIConfigurationTestResult:
    row = await session.get(AIProviderConfiguration, config_id)
    if not row:
        raise HTTPException(status_code=404, detail="Configuration not found")
    api_key = _get_api_key(row)
    config = _parse_config(row.config_json)
    kind = AIProviderKind(row.provider_type)
    if not api_key and not _mock_mode() and (kind != AIProviderKind.CLAUDE_CODE or _needs_api_key(kind, config)):
        row.last_test_status = "not_configured"
        row.last_test_message = "No API key configured."
        row.last_tested_at = datetime.now(timezone.utc)
        return AIConfigurationTestResult(
            ok=False,
            message=row.last_test_message,
            connection_status="failed",
        )
    ctx = _config_ctx(config)
    try:
        impl = AIProviderFactory.create(kind, api_key or ("" if kind == AIProviderKind.CLAUDE_CODE else "mock"), config)
        result = await asyncio.to_thread(impl.test_connection, ctx)
    except AIProviderError as exc:
        row.last_test_status = "error"
        row.last_test_message = exc.message
        row.last_tested_at = datetime.now(timezone.utc)
        return AIConfigurationTestResult(ok=False, message=exc.message, connection_status="failed")

    row.last_test_status = "ok" if result.ok else "error"
    row.last_test_message = result.message
    row.last_tested_at = datetime.now(timezone.utc)
    status = "connected" if result.ok else "failed"
    return AIConfigurationTestResult(
        ok=result.ok,
        message=result.message,
        mock=result.mock,
        connection_status=status,
    )


async def list_configuration_models(session: AsyncSession, config_id: int) -> AIModelListResponse:
    row = await session.get(AIProviderConfiguration, config_id)
    if not row:
        raise HTTPException(status_code=404, detail="Configuration not found")

    cached = _MODEL_LIST_CACHE.get(config_id)
    if cached and time.time() - cached[0] < _MODEL_LIST_CACHE_TTL_SEC:
        return cached[1]

    api_key = _get_api_key(row)
    if AIProviderKind(row.provider_type) == AIProviderKind.CLAUDE_CODE:
        models, source = AIProviderFactory.create(AIProviderKind.CLAUDE_CODE, api_key).list_models()
        return AIModelListResponse(
            configuration_id=config_id,
            models=[AIModelOption(id=m.id, name=m.name) for m in models],
            source=source,
            message="Claude Code runs only with haiku, sonnet or opus.",
        )
    if not api_key and not _mock_mode():
        raise HTTPException(
            status_code=400,
            detail={"error_code": "missing_api_key", "message": "Configure an API key before listing models"},
        )
    impl = AIProviderFactory.create(AIProviderKind(row.provider_type), api_key or "mock")
    try:
        if AIProviderKind(row.provider_type) == AIProviderKind.CURSOR and hasattr(impl, "list_models_detailed"):
            detailed = impl.list_models_detailed()
            models = detailed.models
            source = detailed.source
            error_code = detailed.error_code
            message = detailed.message
        else:
            models, source = impl.list_models()
            error_code = None
            message = None
    except AIProviderError as exc:
        status = 502
        if exc.error_type in ("authentication_failed", "missing_api_key"):
            status = 401 if exc.error_type == "authentication_failed" else 400
        elif exc.error_type == "timeout":
            status = 504
        elif exc.error_type in ("network_error", "worker_unavailable"):
            status = 503
        raise HTTPException(
            status_code=status,
            detail={"error_code": exc.error_type, "message": exc.message},
        ) from exc

    response = AIModelListResponse(
        configuration_id=config_id,
        models=[AIModelOption(id=m.id, name=m.name) for m in models[:300]],
        source=source,
        error_code=error_code,
        message=message,
    )
    if AIProviderKind(row.provider_type) == AIProviderKind.CURSOR and models:
        _MODEL_LIST_CACHE[config_id] = (time.time(), response)
    return response

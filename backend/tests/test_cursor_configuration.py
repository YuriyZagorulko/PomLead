"""Cursor provider configuration and model discovery tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient

from app.ai.providers.cursor_provider import CursorProvider


@pytest.fixture(autouse=True)
def mock_providers(monkeypatch):
    monkeypatch.setenv("POMLEAD_MOCK_PROVIDERS", "1")


@pytest.mark.asyncio
async def test_create_cursor_without_api_key(async_client: AsyncClient):
    r = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "Cursor — Draft", "provider_type": "cursor"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["has_api_key"] is False
    assert body["provider_type"] == "cursor"


@pytest.mark.asyncio
async def test_save_cursor_api_key_then_list_models(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "Cursor", "provider_type": "cursor"},
    )
    cid = created.json()["id"]
    await async_client.put(
        f"/api/v1/ai/configurations/{cid}",
        json={"api_key": "cursor-test-key-12345"},
    )
    models = await async_client.get(f"/api/v1/ai/configurations/{cid}/models")
    assert models.status_code == 200
    data = models.json()
    assert data["source"] == "mock"
    assert any(m["id"] == "auto-smart" for m in data["models"])


@pytest.mark.asyncio
async def test_list_models_uses_saved_key_when_input_blank(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={
            "name": "Cursor Saved",
            "provider_type": "cursor",
            "api_key": "stored-cursor-key",
        },
    )
    cid = created.json()["id"]
    r = await async_client.get(f"/api/v1/ai/configurations/{cid}/models")
    assert r.status_code == 200
    assert len(r.json()["models"]) >= 1


@pytest.mark.asyncio
async def test_update_cursor_preserves_key_and_model(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={
            "name": "Cursor",
            "provider_type": "cursor",
            "api_key": "keep-me-key",
            "model_id": "auto-smart",
        },
    )
    cid = created.json()["id"]
    updated = await async_client.put(
        f"/api/v1/ai/configurations/{cid}",
        json={"name": "Cursor Main"},
    )
    body = updated.json()
    assert body["has_api_key"] is True
    assert body["masked_api_key"] == "ke****ey"
    assert body["model_id"] == "auto-smart"


@pytest.mark.asyncio
async def test_select_and_persist_cursor_model(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "C", "provider_type": "cursor", "api_key": "k", "model_id": "auto-smart"},
    )
    cid = created.json()["id"]
    get_one = await async_client.get("/api/v1/ai/configurations")
    row = next(x for x in get_one.json() if x["id"] == cid)
    assert row["effective_model"] == "auto-smart"


@pytest.mark.asyncio
async def test_custom_model_id_persistence(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={
            "name": "C custom",
            "provider_type": "cursor",
            "api_key": "k",
            "use_custom_model": True,
            "custom_model_id": "my-custom-model",
        },
    )
    cid = created.json()["id"]
    listed = await async_client.get("/api/v1/ai/configurations")
    row = next(x for x in listed.json() if x["id"] == cid)
    assert row["use_custom_model"] is True
    assert row["effective_model"] == "my-custom-model"


@pytest.mark.asyncio
async def test_list_models_missing_key_error(async_client: AsyncClient, monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "No key", "provider_type": "cursor"},
    )
    cid = created.json()["id"]
    r = await async_client.get(f"/api/v1/ai/configurations/{cid}/models")
    assert r.status_code == 400
    assert r.json()["detail"]["error_code"] == "missing_api_key"


def test_cursor_provider_parses_sdk_model_array(monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    provider = CursorProvider("test-key")

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = b'{"models":[{"id":"claude-4","name":"Claude 4"}],"source":"live"}'
    mock_response.json.return_value = {
        "models": [{"id": "claude-4", "name": "Claude 4"}],
        "source": "live",
    }
    mock_response.reason_phrase = "OK"

    mock_client = MagicMock()
    mock_client.post.return_value = mock_response
    mock_client.__enter__ = MagicMock(return_value=mock_client)
    mock_client.__exit__ = MagicMock(return_value=False)

    with patch("app.ai.providers.cursor_provider.httpx.Client", return_value=mock_client):
        detailed = provider.list_models_detailed()

    assert detailed.source == "live"
    assert detailed.models[0].id == "claude-4"
    mock_client.post.assert_called_once()
    call_kwargs = mock_client.post.call_args.kwargs
    assert call_kwargs["json"]["api_key"] == "test-key"


def test_cursor_provider_worker_auth_error(monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    provider = CursorProvider("bad-key")

    mock_response = MagicMock()
    mock_response.status_code = 401
    mock_response.content = b'{"ok":false,"error_code":"authentication_failed","message":"Invalid key"}'
    mock_response.json.return_value = {
        "ok": False,
        "error_code": "authentication_failed",
        "message": "Invalid key",
    }
    mock_response.reason_phrase = "Unauthorized"

    mock_client = MagicMock()
    mock_client.post.return_value = mock_response
    mock_client.__enter__ = MagicMock(return_value=mock_client)
    mock_client.__exit__ = MagicMock(return_value=False)

    from app.ai.providers.errors import AIProviderError

    with patch("app.ai.providers.cursor_provider.httpx.Client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc:
            provider.list_models_detailed()
    assert exc.value.error_type == "authentication_failed"


def test_cursor_provider_maps_network_message(monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    provider = CursorProvider("key")

    mock_response = MagicMock()
    mock_response.status_code = 503
    mock_response.content = b"{}"
    mock_response.json.return_value = {
        "ok": False,
        "error_code": "network_error",
        "message": "Could not reach the Cursor API from pomlead-cursor-worker.",
    }

    mock_client = MagicMock()
    mock_client.post.return_value = mock_response
    mock_client.__enter__ = MagicMock(return_value=mock_client)
    mock_client.__exit__ = MagicMock(return_value=False)

    from app.ai.providers.errors import AIProviderError

    with patch("app.ai.providers.cursor_provider.httpx.Client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc:
            provider.list_models_detailed()
    assert exc.value.error_type == "network_error"


def test_cursor_provider_empty_catalog_metadata(monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    provider = CursorProvider("key")

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = b"{}"
    mock_response.json.return_value = {
        "models": [],
        "source": "live",
        "error_code": "empty_catalog",
        "message": "Cursor returned no models for this API key.",
    }

    mock_client = MagicMock()
    mock_client.post.return_value = mock_response
    mock_client.__enter__ = MagicMock(return_value=mock_client)
    mock_client.__exit__ = MagicMock(return_value=False)

    with patch("app.ai.providers.cursor_provider.httpx.Client", return_value=mock_client):
        detailed = provider.list_models_detailed()

    assert detailed.error_code == "empty_catalog"
    assert detailed.models == []

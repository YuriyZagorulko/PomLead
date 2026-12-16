import pytest
from httpx import AsyncClient

from app.core.secrets import decrypt_secrets, encrypt_secrets, mask_secret


@pytest.fixture(autouse=True)
def mock_providers(monkeypatch):
    monkeypatch.setenv("POMLEAD_MOCK_PROVIDERS", "1")


@pytest.mark.asyncio
async def test_provider_catalog(async_client: AsyncClient):
    r = await async_client.get("/api/v1/ai/providers")
    assert r.status_code == 200
    types = {p["provider_type"] for p in r.json()}
    assert types == {"openai", "openrouter", "anthropic", "cursor", "claude_code"}
    cursor = next(p for p in r.json() if p["provider_type"] == "cursor")
    assert cursor["runtime"] == "agent_runtime"


@pytest.mark.asyncio
async def test_create_and_list_configurations(async_client: AsyncClient):
    c = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "OpenAI — Main", "provider_type": "openai", "api_key": "sk-test-1234567890", "model_id": "gpt-4o-mini"},
    )
    assert c.status_code == 201
    body = c.json()
    assert body["has_api_key"] is True
    assert "sk-test" not in str(body)
    assert body["masked_api_key"] == "sk****90"

    r = await async_client.get("/api/v1/ai/configurations")
    assert len(r.json()) >= 1


@pytest.mark.asyncio
async def test_multiple_same_provider_type(async_client: AsyncClient):
    await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "OR Main", "provider_type": "openrouter", "api_key": "or-key-1", "model_id": "openai/gpt-4o-mini"},
    )
    await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "OR Backup", "provider_type": "openrouter", "api_key": "or-key-2", "model_id": "openai/gpt-4o-mini"},
    )
    r = await async_client.get("/api/v1/ai/configurations")
    assert sum(1 for x in r.json() if x["provider_type"] == "openrouter") >= 2


@pytest.mark.asyncio
async def test_update_without_replacing_secret(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "Claude", "provider_type": "anthropic", "api_key": "ant-secret-key", "model_id": "claude-3-5-haiku-latest"},
    )
    cid = created.json()["id"]
    updated = await async_client.put(
        f"/api/v1/ai/configurations/{cid}",
        json={"name": "Claude Work"},
    )
    assert updated.json()["name"] == "Claude Work"
    assert updated.json()["has_api_key"] is True
    assert updated.json()["masked_api_key"] == "an****ey"


@pytest.mark.asyncio
async def test_replace_secret(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "OAI", "provider_type": "openai", "api_key": "sk-old-old-old", "model_id": "gpt-4o-mini"},
    )
    cid = created.json()["id"]
    updated = await async_client.put(
        f"/api/v1/ai/configurations/{cid}",
        json={"api_key": "sk-new-new-new"},
    )
    assert updated.json()["masked_api_key"] == "sk****ew"


@pytest.mark.asyncio
async def test_active_provider_switch(async_client: AsyncClient):
    a = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "A", "provider_type": "openai", "api_key": "sk-aaaa", "model_id": "gpt-4o-mini"},
    )
    b = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "B", "provider_type": "openrouter", "api_key": "or-bbbb", "model_id": "openai/gpt-4o-mini"},
    )
    id_a, id_b = a.json()["id"], b.json()["id"]
    await async_client.put(f"/api/v1/ai/configurations/{id_a}/active")
    await async_client.put(f"/api/v1/ai/configurations/{id_b}/active")
    active = await async_client.get("/api/v1/ai/active")
    assert active.json()["active"]["id"] == id_b
    listed = await async_client.get("/api/v1/ai/configurations")
    active_rows = [x for x in listed.json() if x["is_active"]]
    assert len(active_rows) == 1


@pytest.mark.asyncio
async def test_delete_active_clears_active(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "Temp", "provider_type": "openai", "api_key": "sk-temp", "model_id": "gpt-4o-mini"},
    )
    cid = created.json()["id"]
    await async_client.put(f"/api/v1/ai/configurations/{cid}/active")
    await async_client.delete(f"/api/v1/ai/configurations/{cid}")
    active = await async_client.get("/api/v1/ai/active")
    assert active.json()["active"] is None


@pytest.mark.asyncio
async def test_connection_test_mock(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "Test", "provider_type": "cursor", "api_key": "cursor-key", "model_id": "auto-smart"},
    )
    cid = created.json()["id"]
    r = await async_client.post(f"/api/v1/ai/configurations/{cid}/test")
    assert r.json()["ok"] is True
    assert r.json()["mock"] is True


@pytest.mark.asyncio
async def test_openrouter_invalid_model_on_update(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "OR", "provider_type": "openrouter", "api_key": "or-x", "use_custom_model": True, "custom_model_id": "bad-id"},
    )
    assert created.status_code == 400


@pytest.mark.asyncio
async def test_list_models(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/ai/configurations",
        json={"name": "M", "provider_type": "openai", "api_key": "sk-models", "model_id": "gpt-4o-mini"},
    )
    cid = created.json()["id"]
    r = await async_client.get(f"/api/v1/ai/configurations/{cid}/models")
    assert r.status_code == 200
    assert r.json()["source"] == "mock"


def test_encrypt_mask():
    token = encrypt_secrets({"api_key": "secret"})
    assert decrypt_secrets(token)["api_key"] == "secret"
    assert mask_secret("secret") == "se****et"

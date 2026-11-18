from __future__ import annotations

import os

import httpx

from app.ai.providers.base import AIConnectionTestResult, AIModelInfo, ProviderConfigContext
from app.ai.providers.errors import classify_ai_http_error, classify_ai_request_error
from app.core.ai_enums import AIProviderKind, AIProviderRuntime, OPENROUTER_KNOWN_MODELS


class OpenRouterProvider:
    kind = AIProviderKind.OPENROUTER
    display_name = "OpenRouter"
    runtime = AIProviderRuntime.CHAT_COMPLETION
    base_url = "https://openrouter.ai/api/v1"

    def __init__(self, api_key: str, *, timeout: float = 60.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://pomlead.local",
            "X-Title": "PomLead",
        }

    def list_models(self) -> tuple[list[AIModelInfo], str]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                r = client.get(f"{self.base_url}/models", headers=self._headers())
                r.raise_for_status()
                items = r.json().get("data") or []
            models = [
                AIModelInfo(id=m["id"], name=m.get("name") or m["id"])
                for m in items
                if isinstance(m, dict) and m.get("id")
            ]
            models.sort(key=lambda x: x.id)
            return models[:300], "live"
        except httpx.HTTPError:
            return [AIModelInfo(id=m["id"], name=m["name"]) for m in OPENROUTER_KNOWN_MODELS], "catalog"

    def validate_model_id(self, model_id: str) -> tuple[bool, str | None]:
        if not model_id.strip() or "/" not in model_id:
            return False, "OpenRouter model IDs must use vendor/model format"
        return True, None

    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        model = ctx.effective_model()
        if not model:
            return AIConnectionTestResult(ok=False, message="Select a model before testing.", status="failed")
        try:
            with httpx.Client(timeout=self.timeout) as client:
                r = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "max_tokens": 1,
                        "messages": [{"role": "user", "content": "Reply with OK"}],
                    },
                )
                r.raise_for_status()
            return AIConnectionTestResult(
                ok=True,
                message=f"OpenRouter inference succeeded with {model}.",
                status="connected",
            )
        except httpx.HTTPStatusError as exc:
            err = classify_ai_http_error(exc)
            return AIConnectionTestResult(ok=False, message=err.message, status="failed")
        except httpx.RequestError as exc:
            err = classify_ai_request_error(exc)
            return AIConnectionTestResult(ok=False, message=err.message, status="failed")


class MockOpenRouterProvider(OpenRouterProvider):
    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        model = ctx.effective_model() or "openai/gpt-4o-mini"
        return AIConnectionTestResult(
            ok=True,
            message=f"Mock OpenRouter inference test for {model}.",
            mock=True,
            status="connected",
        )

    def list_models(self) -> tuple[list[AIModelInfo], str]:
        return [AIModelInfo(id=m["id"], name=m["name"]) for m in OPENROUTER_KNOWN_MODELS], "mock"


def build_openrouter_provider(api_key: str) -> OpenRouterProvider:
    if os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes"):
        return MockOpenRouterProvider(api_key or "mock")
    return OpenRouterProvider(api_key)

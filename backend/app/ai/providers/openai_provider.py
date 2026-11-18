from __future__ import annotations

import os

import httpx

from app.ai.providers.base import AIConnectionTestResult, AIModelInfo, ProviderConfigContext
from app.ai.providers.errors import classify_ai_http_error, classify_ai_request_error
from app.core.ai_enums import AIProviderKind, AIProviderRuntime, OPENAI_KNOWN_MODELS


class OpenAIProvider:
    kind = AIProviderKind.OPENAI
    display_name = "OpenAI"
    runtime = AIProviderRuntime.CHAT_COMPLETION
    base_url = "https://api.openai.com/v1"

    def __init__(self, api_key: str, *, timeout: float = 60.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    def list_models(self) -> tuple[list[AIModelInfo], str]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                r = client.get(f"{self.base_url}/models", headers=self._headers())
                r.raise_for_status()
                items = r.json().get("data") or []
            models = sorted(
                [AIModelInfo(id=m["id"], name=m["id"]) for m in items if isinstance(m, dict) and m.get("id")],
                key=lambda x: x.id,
            )
            return models, "live"
        except httpx.HTTPError:
            return [AIModelInfo(id=m["id"], name=m["name"]) for m in OPENAI_KNOWN_MODELS], "catalog"

    def validate_model_id(self, model_id: str) -> tuple[bool, str | None]:
        if not model_id.strip():
            return False, "Model ID is required"
        return True, None

    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        model = ctx.effective_model() or "gpt-4o-mini"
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
                message=f"OpenAI inference succeeded with model {model}.",
                status="connected",
            )
        except httpx.HTTPStatusError as exc:
            err = classify_ai_http_error(exc)
            return AIConnectionTestResult(ok=False, message=err.message, status="failed")
        except httpx.RequestError as exc:
            err = classify_ai_request_error(exc)
            return AIConnectionTestResult(ok=False, message=err.message, status="failed")


class MockOpenAIProvider(OpenAIProvider):
    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        model = ctx.effective_model() or "gpt-4o-mini"
        return AIConnectionTestResult(
            ok=True,
            message=f"Mock OpenAI inference test for {model}.",
            mock=True,
            status="connected",
        )

    def list_models(self) -> tuple[list[AIModelInfo], str]:
        return [AIModelInfo(id=m["id"], name=m["name"]) for m in OPENAI_KNOWN_MODELS], "mock"


def build_openai_provider(api_key: str) -> OpenAIProvider:
    if os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes"):
        return MockOpenAIProvider(api_key or "mock")
    return OpenAIProvider(api_key)

from __future__ import annotations

import os
import time

import httpx

from app.ai.providers.base import AgentResult, AIConnectionTestResult, AIModelInfo, GenerateOptions, ProviderConfigContext
from app.ai.providers.errors import AIProviderError
from app.ai.structured import extract_json, schema_instruction, validate
from app.core.ai_enums import AIProviderKind, AIProviderRuntime

CURSOR_WORKER_URL = os.getenv("CURSOR_WORKER_URL", "http://pomlead-cursor-worker:8099")
CURSOR_WORKER_ATTEMPTS = int(os.getenv("CURSOR_WORKER_ATTEMPTS", "3"))


class CursorModelListResult:
    def __init__(
        self,
        models: list[AIModelInfo],
        source: str,
        *,
        error_code: str | None = None,
        message: str | None = None,
    ) -> None:
        self.models = models
        self.source = source
        self.error_code = error_code
        self.message = message


def _retryable_worker_error(code: str, message: str) -> bool:
    if code in ("network_error", "timeout", "worker_unavailable"):
        return True
    if code == "sdk_error" and "network" in message.lower():
        return True
    return False


class CursorProvider:
    kind = AIProviderKind.CURSOR
    display_name = "Cursor"
    runtime = AIProviderRuntime.AGENT_RUNTIME

    def __init__(self, api_key: str, *, timeout: float = 120.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def _post_once(self, path: str, json_body: dict) -> dict:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                r = client.post(
                    f"{CURSOR_WORKER_URL}{path}",
                    json=json_body,
                    headers={"X-PomLead-Internal": "1"},
                )
        except httpx.TimeoutException as exc:
            raise AIProviderError("timeout", "Cursor worker request timed out") from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                "worker_unavailable",
                "Cursor worker unavailable. Start pomlead-cursor-worker in Docker.",
            ) from exc

        try:
            data = r.json() if r.content else {}
        except ValueError:
            data = {}

        if r.status_code >= 400 or data.get("ok") is False:
            code = str(data.get("error_code") or "worker_error")
            message = str(data.get("message") or r.reason_phrase or "Cursor worker error")
            if r.status_code in (401, 403) or code == "authentication_failed":
                raise AIProviderError("authentication_failed", message, r.status_code)
            if code == "missing_api_key":
                raise AIProviderError("missing_api_key", message, r.status_code)
            if code == "network_error" or (r.status_code == 503 and code in ("network_error", "timeout")):
                raise AIProviderError("network_error", message, r.status_code)
            raise AIProviderError(code, message, r.status_code)

        return data

    def _post(self, path: str, json_body: dict) -> dict:
        last: AIProviderError | None = None
        attempts = max(1, CURSOR_WORKER_ATTEMPTS)
        for attempt in range(attempts):
            try:
                return self._post_once(path, json_body)
            except AIProviderError as exc:
                last = exc
                if not _retryable_worker_error(exc.error_type, exc.message) or attempt >= attempts - 1:
                    raise
                time.sleep(0.4 * (attempt + 1))
        assert last is not None
        raise last

    def list_models(self) -> tuple[list[AIModelInfo], str]:
        result = self.list_models_detailed()
        return result.models, result.source

    def list_models_detailed(self) -> CursorModelListResult:
        data = self._post("/internal/models", {"api_key": self.api_key})
        models = [
            AIModelInfo(id=m["id"], name=m.get("name") or m["id"])
            for m in data.get("models") or []
            if m.get("id")
        ]
        return CursorModelListResult(
            models=models,
            source=data.get("source", "live"),
            error_code=data.get("error_code"),
            message=data.get("message"),
        )

    def validate_model_id(self, model_id: str) -> tuple[bool, str | None]:
        if not model_id.strip():
            return False, "Model ID is required"
        return True, None

    def complete(self, system: str, user: str, model_id: str | None) -> str:
        data = self._post(
            "/internal/complete",
            {
                "api_key": self.api_key,
                "model_id": model_id,
                "system": system,
                "user": user,
            },
        )
        text = str(data.get("text") or "").strip()
        if not text:
            raise AIProviderError("empty_response", "The Cursor agent returned an empty message")
        return text

    def generate(self, prompt: str, options: GenerateOptions) -> AgentResult:
        """Generate through the Cursor agent.

        Cursor has no schema support, so with a schema the JSON is parsed from the
        text and validated here; an invalid answer gets one automatic retry.
        """
        system = "\n\n".join(part.strip() for part in (options.system, options.append_system) if part and part.strip())
        if options.json_schema is None:
            try:
                return AgentResult(text=self.complete(system, prompt, options.model))
            except AIProviderError as exc:
                return AgentResult(error=exc.message, error_code=exc.error_type)
        system = (system + "\n\n" + schema_instruction(options.json_schema)).strip()
        last_error = "Invalid JSON"
        for attempt in (1, 2):
            try:
                text = self.complete(system, prompt, options.model)
            except AIProviderError as exc:
                return AgentResult(error=exc.message, error_code=exc.error_type, attempts=attempt)
            try:
                value = extract_json(text)
            except ValueError as exc:
                last_error = str(exc)
                continue
            problems = validate(value, options.json_schema)
            if not problems:
                return AgentResult(text=text, structured=value, attempts=attempt)
            last_error = "; ".join(problems[:5])
        return AgentResult(
            error=f"Cursor returned JSON that does not match the schema after 2 attempts: {last_error}",
            error_code="invalid_json",
            attempts=2,
        )

    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        model = ctx.effective_model()
        try:
            data = self._post(
                "/internal/test",
                {
                    "api_key": self.api_key,
                    "model_id": model,
                    "prompt": "Reply with exactly: POMLEAD_OK",
                },
            )
            return AIConnectionTestResult(
                ok=bool(data.get("ok")),
                message=data.get("message") or "Cursor agent test completed.",
                mock=bool(data.get("mock")),
                status="connected" if data.get("ok") else "failed",
            )
        except AIProviderError as exc:
            return AIConnectionTestResult(ok=False, message=exc.message, status="failed")


class MockCursorProvider(CursorProvider):
    def complete(self, system: str, user: str, model_id: str | None) -> str:
        if "JSON Schema" in system:
            from app.ai.mock_agent import mock_structured_json

            return mock_structured_json(system + "\n" + user)
        who = user[:60] if user else "contact"
        return f"Hello — I noticed your work ({who}). I'd like to connect about a relevant opportunity."

    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        model = ctx.effective_model() or "auto-smart"
        return AIConnectionTestResult(
            ok=True,
            message=f"Mock Cursor agent test for {model} (no usage consumed).",
            mock=True,
            status="connected",
        )

    def list_models_detailed(self) -> CursorModelListResult:
        return CursorModelListResult(
            models=[AIModelInfo(id="auto-smart", name="Cursor Router (auto-smart)")],
            source="mock",
        )

    def _post(self, path: str, json_body: dict) -> dict:
        return self._post_once(path, json_body)


def build_cursor_provider(api_key: str) -> CursorProvider:
    if os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes"):
        return MockCursorProvider(api_key or "mock")
    return CursorProvider(api_key)

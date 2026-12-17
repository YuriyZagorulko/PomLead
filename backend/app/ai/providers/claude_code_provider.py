"""Claude Code (headless CLI) provider.

The CLI runs in the internal `pomlead-claude-worker` container:
`claude -p <prompt> --output-format json [--json-schema ...] --tools "" --permission-mode dontAsk`
in an empty temporary directory. Extra system instructions (append_system_prompt) are written to a
file in that directory and passed with --append-system-prompt-file. This module sends the request and parses the CLI's JSON result.

Auth modes:
- "oauth_token" (default): the worker uses CLAUDE_CODE_OAUTH_TOKEN from its environment
  (created with `claude setup-token`), never an API key.
- "api_key": runs with `--bare` and ANTHROPIC_API_KEY from this configuration;
  the OAuth token is not used in bare mode. Optional --max-budget-usd per run.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import httpx

from app.ai.providers.base import (
    AgentResult,
    AIConnectionTestResult,
    AIModelInfo,
    GenerateOptions,
    ProviderConfigContext,
)
from app.ai.providers.errors import AIProviderError
from app.core.ai_enums import AIProviderKind, AIProviderRuntime

CLAUDE_WORKER_URL = os.getenv("CLAUDE_WORKER_URL", "http://pomlead-claude-worker:8098")

AUTH_MODES = ("oauth_token", "api_key")
DEFAULT_TIMEOUT_SEC = 120
MAX_TIMEOUT_SEC = 900

# The only values ever passed to `--model`. Anything else is rejected before the CLI runs.
CLAUDE_MODEL_ALIASES = ("haiku", "sonnet", "opus")

CLAUDE_CODE_MODELS = [
    AIModelInfo(id="haiku", name="Haiku (latest)"),
    AIModelInfo(id="sonnet", name="Sonnet (latest)"),
    AIModelInfo(id="opus", name="Opus (latest)"),
]


def claude_model(value: str | None) -> str:
    """Return a whitelisted model alias, or raise.

    A model is always required: without `--model` the CLI picks its own default,
    which on a Claude subscription can be Opus.
    """
    alias = (value or "").strip().lower()
    if not alias:
        raise AIProviderError(
            "model_required", "Choose a Claude Code model (haiku, sonnet or opus); runs without a model are not started."
        )
    if alias not in CLAUDE_MODEL_ALIASES:
        shown = str(value).strip()[:40]
        raise AIProviderError("invalid_model", f"Unsupported Claude Code model '{shown}': use haiku, sonnet or opus.")
    return alias


@dataclass
class ClaudeCodeSettings:
    auth_mode: str = "oauth_token"
    timeout_sec: int = DEFAULT_TIMEOUT_SEC
    max_budget_usd: float | None = None

    @classmethod
    def from_config(cls, config: dict[str, Any] | None) -> "ClaudeCodeSettings":
        config = config or {}
        mode = config.get("claude_auth_mode") or "oauth_token"
        timeout = int(config.get("timeout_sec") or DEFAULT_TIMEOUT_SEC)
        budget = config.get("max_budget_usd")
        return cls(
            auth_mode=mode if mode in AUTH_MODES else "oauth_token",
            timeout_sec=max(10, min(timeout, MAX_TIMEOUT_SEC)),
            max_budget_usd=float(budget) if budget not in (None, "") else None,
        )


def _redact(text: str, *secrets: str | None) -> str:
    for secret in secrets:
        if secret and len(secret) >= 8:
            text = text.replace(secret, "[redacted]")
    return text


def parse_cli_output(
    *,
    exit_code: int | None,
    stdout: str,
    stderr: str = "",
    expect_structured: bool,
    timed_out: bool = False,
    secrets: tuple[str | None, ...] = (),
) -> AgentResult:
    """Turn the CLI's `--output-format json` result into an AgentResult.

    A run fails when it timed out, stdout is not the JSON result, `is_error` is
    set, the subtype is not "success", the exit code is non-zero, or a schema
    was requested and `structured_output` is missing (e.g. the model declined).
    """
    if timed_out:
        return AgentResult(error="Claude Code timed out", error_code="timeout")
    try:
        data = json.loads(stdout) if stdout.strip() else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        detail = _redact((stderr or stdout or "").strip(), *secrets)[:300]
        message = f"Claude Code exited with code {exit_code}" if exit_code else "Claude Code returned no JSON result"
        return AgentResult(error=f"{message}: {detail}" if detail else message, error_code="cli_error")

    cost = data.get("total_cost_usd")
    cost = float(cost) if isinstance(cost, (int, float)) else None
    result_text = data.get("result") if isinstance(data.get("result"), str) else None
    subtype = data.get("subtype")
    if data.get("is_error") or (subtype and subtype != "success") or (exit_code not in (0, None)):
        reason = result_text or subtype or f"exit code {exit_code}"
        return AgentResult(
            error=_redact(f"Claude Code failed: {reason}", *secrets)[:500],
            error_code=str(subtype) if subtype and subtype != "success" else "agent_error",
            cost_usd=cost,
        )
    structured = data.get("structured_output")
    if expect_structured and not isinstance(structured, dict):
        snippet = (result_text or "").strip()[:200]
        return AgentResult(
            text=result_text,
            error="Claude Code returned no structured output" + (f": {snippet}" if snippet else ""),
            error_code="no_structured_output",
            cost_usd=cost,
        )
    return AgentResult(text=result_text, structured=structured if isinstance(structured, dict) else None, cost_usd=cost)


class ClaudeCodeProvider:
    kind = AIProviderKind.CLAUDE_CODE
    display_name = "Claude Code"
    runtime = AIProviderRuntime.AGENT_RUNTIME

    def __init__(self, api_key: str = "", config: dict[str, Any] | None = None) -> None:
        self.api_key = api_key or ""
        self.settings = ClaudeCodeSettings.from_config(config)

    def build_request(self, prompt: str, options: GenerateOptions) -> dict[str, Any]:
        """The worker request body. Raises AIProviderError for a missing or unlisted model."""
        body: dict[str, Any] = {
            "prompt": prompt,
            "system": options.system or None,
            "append_system_prompt": options.append_system or None,
            "json_schema": options.json_schema,
            "model": claude_model(options.model),
            "auth_mode": self.settings.auth_mode,
            "timeout_sec": float(options.timeout_sec or self.settings.timeout_sec),
        }
        if self.settings.auth_mode == "api_key":
            if not self.api_key:
                raise AIProviderError("missing_api_key", "API key mode needs an Anthropic API key in this configuration.")
            body["api_key"] = self.api_key
            budget = options.max_budget_usd if options.max_budget_usd is not None else self.settings.max_budget_usd
            if budget:
                body["max_budget_usd"] = budget
        return body

    def _request(self, prompt: str, options: GenerateOptions) -> dict:
        body = self.build_request(prompt, options)
        timeout = body["timeout_sec"]
        try:
            with httpx.Client(timeout=timeout + 15) as client:
                response = client.post(
                    f"{CLAUDE_WORKER_URL}/internal/generate", json=body, headers={"X-PomLead-Internal": "1"}
                )
        except httpx.TimeoutException as exc:
            raise AIProviderError("timeout", "Claude Code worker request timed out") from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                "worker_unavailable", "Claude Code worker unavailable. Start pomlead-claude-worker in Docker."
            ) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400 or data.get("ok") is False:
            message = _redact(str(data.get("message") or "Claude Code worker error"), self.api_key)
            raise AIProviderError(str(data.get("error_code") or "worker_error"), message, response.status_code)
        return data

    def generate(self, prompt: str, options: GenerateOptions) -> AgentResult:
        try:
            data = self._request(prompt, options)
        except AIProviderError as exc:
            return AgentResult(error=exc.message, error_code=exc.error_type)
        return parse_cli_output(
            exit_code=data.get("exit_code"),
            stdout=str(data.get("stdout") or ""),
            stderr=str(data.get("stderr") or ""),
            expect_structured=options.json_schema is not None,
            timed_out=bool(data.get("timed_out")),
            secrets=(self.api_key,),
        )

    def complete(self, system: str, user: str, model_id: str | None) -> str:
        result = self.generate(user, GenerateOptions(system=system, model=model_id, timeout_sec=self.settings.timeout_sec))
        if not result.ok:
            raise AIProviderError(result.error_code or "agent_error", result.error or "Claude Code failed")
        text = (result.text or "").strip()
        if not text:
            raise AIProviderError("empty_response", "Claude Code returned an empty message")
        return text

    def list_models(self) -> tuple[list[AIModelInfo], str]:
        return list(CLAUDE_CODE_MODELS), "aliases"

    def validate_model_id(self, model_id: str) -> tuple[bool, str | None]:
        try:
            claude_model(model_id)
        except AIProviderError as exc:
            return False, exc.message
        return True, None

    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        result = self.generate(
            "Reply with exactly: POMLEAD_OK",
            GenerateOptions(model=ctx.effective_model(), timeout_sec=min(self.settings.timeout_sec, 120)),
        )
        if not result.ok:
            return AIConnectionTestResult(ok=False, message=result.error or "Claude Code test failed", status="failed")
        ok = "POMLEAD_OK" in (result.text or "")
        cost = f" Cost ${result.cost_usd:.4f}." if result.cost_usd is not None else ""
        message = ("Claude Code responded." if ok else f"Unexpected reply: {(result.text or '')[:80]}") + cost
        return AIConnectionTestResult(ok=ok, message=message, status="connected" if ok else "failed")


class MockClaudeCodeProvider(ClaudeCodeProvider):
    def generate(self, prompt: str, options: GenerateOptions) -> AgentResult:
        from app.ai.mock_agent import sample_from_schema

        try:
            claude_model(options.model)  # same model rule as the real provider
        except AIProviderError as exc:
            return AgentResult(error=exc.message, error_code=exc.error_type)

        if options.json_schema is not None:
            return AgentResult(text="", structured=sample_from_schema(options.json_schema), cost_usd=0.0)
        if "POMLEAD_OK" in prompt:
            return AgentResult(text="POMLEAD_OK", cost_usd=0.0)
        return AgentResult(text=f"Mock Claude Code reply for: {prompt[:60]}", cost_usd=0.0)

    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult:
        return AIConnectionTestResult(ok=True, message="Mock Claude Code test (no usage consumed).", mock=True, status="connected")


def build_claude_code_provider(api_key: str = "", config: dict[str, Any] | None = None) -> ClaudeCodeProvider:
    if os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes"):
        return MockClaudeCodeProvider(api_key, config)
    return ClaudeCodeProvider(api_key, config)

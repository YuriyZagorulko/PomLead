from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.ai_enums import AIProviderKind, AIProviderRuntime


@dataclass
class AIModelInfo:
    id: str
    name: str
    raw: dict[str, Any] | None = None


@dataclass
class AIConnectionTestResult:
    ok: bool
    message: str
    mock: bool = False
    status: str = "unknown"


@dataclass
class ProviderConfigContext:
    model_id: str | None = None
    custom_model_id: str | None = None
    use_custom_model: bool = False

    def effective_model(self) -> str | None:
        if self.use_custom_model and self.custom_model_id:
            return self.custom_model_id.strip()
        return (self.model_id or "").strip() or None


class AIProvider(Protocol):
    kind: AIProviderKind
    display_name: str
    runtime: AIProviderRuntime

    def test_connection(self, ctx: ProviderConfigContext) -> AIConnectionTestResult: ...

    def list_models(self) -> tuple[list[AIModelInfo], str]: ...

    def validate_model_id(self, model_id: str) -> tuple[bool, str | None]: ...


@dataclass
class ProviderCatalogEntry:
    provider_type: AIProviderKind
    label: str
    description: str
    runtime: AIProviderRuntime
    supports_live_models: bool = True
    test_warning: str | None = None


# ---------------------------------------------------------------- agent generation


@dataclass
class GenerateOptions:
    """Options for one agent generation call."""

    system: str | None = None
    # Extra system instructions (e.g. a skill's text). Claude Code gets them through
    # --append-system-prompt-file; Cursor gets them in the prompt after the system text.
    append_system: str | None = None
    # When set, the provider must return an object matching this JSON Schema in AgentResult.structured.
    json_schema: dict[str, Any] | None = None
    model: str | None = None
    timeout_sec: float = 120.0
    max_budget_usd: float | None = None


@dataclass
class AgentResult:
    text: str | None = None
    structured: dict[str, Any] | None = None
    cost_usd: float | None = None
    error: str | None = None
    # Short machine-readable reason for errors (timeout, auth, no_structured_output, invalid_json, ...).
    error_code: str | None = None
    attempts: int = 1

    @property
    def ok(self) -> bool:
        return self.error is None


class AgentProvider(Protocol):
    """Common interface for agents that generate text (Cursor, Claude Code)."""

    def generate(self, prompt: str, options: GenerateOptions) -> AgentResult: ...

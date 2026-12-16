from __future__ import annotations

from app.ai.providers.anthropic_provider import build_anthropic_provider
from typing import Any

from app.ai.providers.base import AIProvider, ProviderCatalogEntry
from app.ai.providers.claude_code_provider import build_claude_code_provider
from app.ai.providers.cursor_provider import build_cursor_provider
from app.ai.providers.errors import AIProviderError
from app.ai.providers.openai_provider import build_openai_provider
from app.ai.providers.openrouter_provider import build_openrouter_provider
from app.core.ai_enums import (
    AI_PROVIDER_DESCRIPTIONS,
    AI_PROVIDER_LABELS,
    AI_PROVIDER_RUNTIME,
    AIProviderKind,
)


class AIProviderFactory:
    @staticmethod
    def catalog() -> list[ProviderCatalogEntry]:
        entries = []
        for kind in AIProviderKind:
            warning = None
            if kind == AIProviderKind.CURSOR:
                warning = "Cursor test runs may consume Cursor usage credits."
            elif kind == AIProviderKind.CLAUDE_CODE:
                warning = "Test runs use your Claude plan or API credits."
            entries.append(
                ProviderCatalogEntry(
                    provider_type=kind,
                    label=AI_PROVIDER_LABELS[kind],
                    description=AI_PROVIDER_DESCRIPTIONS[kind],
                    runtime=AI_PROVIDER_RUNTIME[kind],
                    test_warning=warning,
                )
            )
        return entries

    @staticmethod
    def create(kind: AIProviderKind, api_key: str, config: dict[str, Any] | None = None) -> AIProvider:
        if kind == AIProviderKind.OPENAI:
            return build_openai_provider(api_key)
        if kind == AIProviderKind.OPENROUTER:
            return build_openrouter_provider(api_key)
        if kind == AIProviderKind.ANTHROPIC:
            return build_anthropic_provider(api_key)
        if kind == AIProviderKind.CURSOR:
            return build_cursor_provider(api_key)
        if kind == AIProviderKind.CLAUDE_CODE:
            return build_claude_code_provider(api_key, config)
        raise AIProviderError("unsupported", f"Provider {kind.value!r} is not implemented")

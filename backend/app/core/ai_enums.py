from __future__ import annotations

from enum import StrEnum


class AIProviderKind(StrEnum):
    OPENAI = "openai"
    OPENROUTER = "openrouter"
    ANTHROPIC = "anthropic"
    CURSOR = "cursor"
    CLAUDE_CODE = "claude_code"


class AIProviderRuntime(StrEnum):
    """How the future Agent Engine should invoke this provider."""

    CHAT_COMPLETION = "chat_completion"
    AGENT_RUNTIME = "agent_runtime"


AI_PROVIDER_LABELS: dict[AIProviderKind, str] = {
    AIProviderKind.OPENAI: "OpenAI",
    AIProviderKind.OPENROUTER: "OpenRouter",
    AIProviderKind.ANTHROPIC: "Anthropic (Claude)",
    AIProviderKind.CURSOR: "Cursor",
    AIProviderKind.CLAUDE_CODE: "Claude Code",
}

AI_PROVIDER_DESCRIPTIONS: dict[AIProviderKind, str] = {
    AIProviderKind.OPENAI: "Official OpenAI chat/completions API.",
    AIProviderKind.OPENROUTER: "OpenRouter unified model gateway (vendor/model IDs).",
    AIProviderKind.ANTHROPIC: "Anthropic Messages API for Claude models.",
    AIProviderKind.CURSOR: "Cursor Agent runtime via official Cursor SDK (not OpenAI-compatible chat).",
    AIProviderKind.CLAUDE_CODE: "Claude Code CLI in headless mode (claude -p), run by the internal claude worker. Uses your Claude login token or an API key.",
}

AI_PROVIDER_RUNTIME: dict[AIProviderKind, AIProviderRuntime] = {
    AIProviderKind.OPENAI: AIProviderRuntime.CHAT_COMPLETION,
    AIProviderKind.OPENROUTER: AIProviderRuntime.CHAT_COMPLETION,
    AIProviderKind.ANTHROPIC: AIProviderRuntime.CHAT_COMPLETION,
    AIProviderKind.CURSOR: AIProviderRuntime.AGENT_RUNTIME,
    AIProviderKind.CLAUDE_CODE: AIProviderRuntime.AGENT_RUNTIME,
}

OPENAI_KNOWN_MODELS: list[dict[str, str]] = [
    {"id": "gpt-4o-mini", "name": "GPT-4o mini"},
    {"id": "gpt-4o", "name": "GPT-4o"},
]

OPENROUTER_KNOWN_MODELS: list[dict[str, str]] = [
    {"id": "openai/gpt-4o-mini", "name": "OpenAI GPT-4o mini (via OpenRouter)"},
]

ANTHROPIC_KNOWN_MODELS: list[dict[str, str]] = [
    {"id": "claude-3-5-haiku-latest", "name": "Claude 3.5 Haiku"},
    {"id": "claude-3-5-sonnet-latest", "name": "Claude 3.5 Sonnet"},
]

CURSOR_KNOWN_MODELS: list[dict[str, str]] = [
    {"id": "auto-smart", "name": "Cursor Router (auto-smart)"},
]

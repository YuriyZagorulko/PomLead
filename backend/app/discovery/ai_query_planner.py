from __future__ import annotations

import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.factory import AIProviderFactory
from app.core.ai_enums import AIProviderRuntime, AIProviderKind
from app.core.secrets import decrypt_secrets
from app.core.search_countries import resolve_country_labels
from app.discovery.query_planner import PlannedQuery, QueryPlanResult, _dedupe_queries, resolve_effective_country_ids
from app.models.ai import AIProviderConfiguration, AIProviderSetting


def _resolve_active_configuration(session: Session) -> AIProviderConfiguration | None:
    singleton = session.execute(select(AIProviderSetting).limit(1)).scalar_one_or_none()
    config_id = singleton.active_configuration_id if singleton else None
    if not config_id:
        config_id = session.scalar(
            select(AIProviderConfiguration.id)
            .where(AIProviderConfiguration.enabled.is_(True))
            .order_by(AIProviderConfiguration.id)
            .limit(1)
        )
    if not config_id:
        return None
    row = session.get(AIProviderConfiguration, config_id)
    if not row or not row.enabled:
        return None
    return row


def _config_chat_tuple(row: AIProviderConfiguration) -> tuple[AIProviderKind, str, str] | None:
    kind = AIProviderKind(row.provider_type)
    from app.core.ai_enums import AI_PROVIDER_RUNTIME

    if AI_PROVIDER_RUNTIME[kind] != AIProviderRuntime.CHAT_COMPLETION:
        return None
    secrets = decrypt_secrets(row.encrypted_secrets)
    api_key = secrets.get("api_key")
    if not api_key:
        return None
    config = json.loads(row.config_json) if row.config_json else {}
    model = config.get("custom_model_id") if config.get("use_custom_model") else config.get("model_id")
    model = model or "gpt-4o-mini"
    return kind, api_key, model


def _active_chat_config(session: Session) -> tuple[AIProviderKind, str, str] | None:
    row = _resolve_active_configuration(session)
    if row is None:
        return None
    return _config_chat_tuple(row)


def complete_with_active_provider(session: Session, system: str, user: str) -> str:
    row = _resolve_active_configuration(session)
    if row is None:
        raise RuntimeError("No active AI provider is configured")
    chat = _config_chat_tuple(row)
    if chat is not None:
        kind, api_key, model = chat
        return _chat_complete(kind, api_key, model, system, user)
    kind = AIProviderKind(row.provider_type)
    if kind == AIProviderKind.CURSOR:
        from app.ai.providers.cursor_provider import build_cursor_provider

        secrets = decrypt_secrets(row.encrypted_secrets)
        api_key = secrets.get("api_key")
        if not api_key:
            raise RuntimeError("Cursor provider is missing an API key")
        config = json.loads(row.config_json) if row.config_json else {}
        model = config.get("custom_model_id") if config.get("use_custom_model") else config.get("model_id")
        provider = build_cursor_provider(api_key)
        return provider.complete(system, user, model)
    if kind == AIProviderKind.CLAUDE_CODE:
        from app.ai.providers.claude_code_provider import build_claude_code_provider

        secrets = decrypt_secrets(row.encrypted_secrets)
        config = json.loads(row.config_json) if row.config_json else {}
        model = config.get("custom_model_id") if config.get("use_custom_model") else config.get("model_id")
        provider = build_claude_code_provider(secrets.get("api_key") or "", config)
        return provider.complete(system, user, model)
    raise RuntimeError(f"Provider {kind.value} cannot generate outreach messages")


def _chat_complete(kind: AIProviderKind, api_key: str, model: str, system: str, user: str) -> str:
    import httpx

    if kind == AIProviderKind.OPENAI:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.2,
                },
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

    if kind == AIProviderKind.OPENROUTER:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

    if kind == AIProviderKind.ANTHROPIC:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": 2048,
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
            )
            r.raise_for_status()
            data = r.json()
            parts = data.get("content") or []
            return "".join(p.get("text", "") for p in parts if isinstance(p, dict))

    raise ValueError(f"Unsupported chat provider for planning: {kind}")


def plan_queries_with_active_chat_provider(
    session: Session,
    *,
    description: str,
    country_ids: list[str],
    industry: str | None,
    keyword_override: str | None,
) -> QueryPlanResult | None:
    active = _active_chat_config(session)
    if not active:
        return None
    kind, api_key, model = active
    # Validate provider can be constructed (Cursor excluded by runtime check above).
    AIProviderFactory.create(kind, api_key)

    countries = resolve_country_labels(resolve_effective_country_ids(description, country_ids))
    country_lines = "\n".join(f"- {c.id}: {c.label} (region: {c.brave_country_code or 'global'})" for c in countries)
    system = (
        "You generate public web search queries to find SOFTWARE DEVELOPMENT AGENCY websites "
        "(portfolios, case studies, our work pages). Output ONLY valid JSON with key queries: "
        "array of {text, country_id, focus}. Never search for end-customer companies. "
        "Respect geography and exclusions from the description. Max 12 queries. English query text."
    )
    user = (
        f"Description:\n{description}\n\n"
        f"Countries:\n{country_lines or '- other'}\n\n"
        f"Industry hint: {industry or 'none'}\n"
        f"Keyword override: {keyword_override or 'none'}\n"
    )
    try:
        raw = _chat_complete(kind, api_key, model, system, user)
    except Exception:
        return None

    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    by_id = {c.id: c for c in countries}
    planned: list[PlannedQuery] = []
    for item in payload.get("queries") or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        cid = item.get("country_id")
        opt = by_id.get(cid) if cid else None
        planned.append(
            PlannedQuery(
                text=text[:300],
                country_id=opt.id if opt else None,
                country_label=opt.label if opt else None,
                brave_country_code=opt.brave_country_code if opt else None,
                focus=str(item.get("focus") or "ai"),
            )
        )
    if not planned:
        return None
    return QueryPlanResult(
        queries=_dedupe_queries(planned, limit=14),
        planner=f"ai:{kind.value}",
        exclusions=[],
        notes=["Generated by active chat-completion AI provider."],
    )

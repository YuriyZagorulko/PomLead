"""Generate outreach drafts for partner agencies with Cursor or Claude Code.

A job holds one item per agency. Agencies are processed with bounded
concurrency; a failure for one agency never stops the batch.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.ai.providers.base import AgentProvider, GenerateOptions
from app.ai.providers.claude_code_provider import build_claude_code_provider, claude_model
from app.ai.providers.cursor_provider import build_cursor_provider
from app.ai.providers.errors import AIProviderError
from app.core.ai_enums import AIProviderKind
from app.core.partner_enums import (
    AGENT_PROVIDERS,
    CHANNELS,
    DEFAULT_FOLLOW_UP_INTERVALS,
    SENT_ACTIVITY,
    SEQUENCE_STAGES,
    SEQUENCE_STEPS,
    STEP_STAGES,
    model_slot,
)
from app.core.secrets import decrypt_secrets
from app.models.ai import AIProviderConfiguration, AIProviderSetting
from app.models.partner_agencies import AgencyContact, OutreachMessage, PartnerAgency, PartnerGenerationJob
from app.services import partner_agencies as agencies
from app.services.partner_offers import check_offer_mode, emphasis_keys, forced_lead
from app.services.partner_humanize import humanize, humanize_enabled, humanize_model
from app.services.partner_prompt import OPT_OUT_LINE, build_prompt, check_message, company_name, is_blocking, message_schema
from app.services.partner_text import banned_phrases, describe, fix_typography, is_violation, signature_for

log = logging.getLogger(__name__)

GENERATION_STEPS = ("initial", "follow_up_1", "follow_up_2")
NO_GENERATION_STAGES = frozenset({"do_not_contact", "not_interested"})
STALE_RUNNING = timedelta(minutes=45)
STALE_QUEUED = timedelta(minutes=15)
EDITABLE_STATUSES = frozenset({"draft", "approved"})


# ---------------------------------------------------------------- agent resolution


@dataclass
class ResolvedAgent:
    provider: AgentProvider
    kind: str
    model: str | None  # the configuration's model: the fallback when no other model is chosen
    timeout_sec: float
    label: str


def _config_model(config: dict) -> str | None:
    model = config.get("custom_model_id") if config.get("use_custom_model") else config.get("model_id")
    return (model or "").strip() or None


def pick_configuration(session: Session, kind: str) -> AIProviderConfiguration | None:
    """The enabled AI Agents configuration of this type; the active one wins."""
    active_id = session.scalar(select(AIProviderSetting.active_configuration_id).limit(1))
    rows = session.scalars(
        select(AIProviderConfiguration)
        .where(AIProviderConfiguration.provider_type == kind, AIProviderConfiguration.enabled.is_(True))
        .order_by(AIProviderConfiguration.id)
    ).all()
    return next((item for item in rows if item.id == active_id), rows[0] if rows else None)


def configuration_model(row: AIProviderConfiguration | None) -> str | None:
    if row is None:
        return None
    return _config_model(json.loads(row.config_json) if row.config_json else {})


def resolve_agent(session: Session, kind: str) -> ResolvedAgent:
    if kind not in AGENT_PROVIDERS:
        raise HTTPException(status_code=422, detail=f"Unknown provider: {kind}")
    row = pick_configuration(session, kind)
    if row is None:
        label = "Cursor" if kind == "cursor" else "Claude Code"
        raise HTTPException(
            status_code=400,
            detail=f"No enabled {label} configuration. Add one in Settings → AI Agents.",
        )
    config = json.loads(row.config_json) if row.config_json else {}
    api_key = decrypt_secrets(row.encrypted_secrets).get("api_key") or ""
    if kind == AIProviderKind.CURSOR.value:
        if not api_key and not _mock_mode():
            raise HTTPException(status_code=400, detail="The Cursor configuration has no API key.")
        return ResolvedAgent(build_cursor_provider(api_key), kind, _config_model(config), 120.0, row.name)
    provider = build_claude_code_provider(api_key, config)
    return ResolvedAgent(provider, kind, _config_model(config), float(provider.settings.timeout_sec), row.name)


def _mock_mode() -> bool:
    import os

    return os.getenv("POMLEAD_MOCK_PROVIDERS", "").lower() in ("1", "true", "yes")


# ---------------------------------------------------------------- models

CURSOR_MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")


def check_model(kind: str, value: str | None) -> str | None:
    """Normalize a model chosen in settings or the Generate dialog. Empty means "not chosen".

    Claude Code accepts only the haiku/sonnet/opus aliases (they become `--model <alias>`);
    a Cursor model is an ID from its model list and goes to the Cursor API, never to a CLI.
    """
    value = (value or "").strip()
    if not value:
        return None
    if kind == AIProviderKind.CLAUDE_CODE.value:
        return claude_model(value)
    if not CURSOR_MODEL_RE.fullmatch(value):
        raise AIProviderError("invalid_model", f"Not a valid Cursor model ID: '{value[:40]}'")
    return value


def model_for(kind: str, channel: str, step: str, *, override: str | None, config: dict, fallback: str | None) -> str | None:
    """Model for one message: the Generate dialog's choice, then the channel+step default
    from Partner Outreach settings, then the AI Agents configuration's model.

    For Claude Code the result is always a whitelisted alias; otherwise AIProviderError is raised,
    so the CLI never starts with its own default model.
    """
    defaults = ((config.get("default_models") or {}).get(kind) or {})
    for candidate in (override, defaults.get(model_slot(channel, step)), fallback):
        if (candidate or "").strip():
            return check_model(kind, candidate)
    if kind == AIProviderKind.CLAUDE_CODE.value:
        return claude_model(None)  # raises model_required
    return None


def _planned_slots(params: "GenerationParams") -> list[tuple[str, str]]:
    pairs = []
    for channel in params.channels:
        for step in params.steps:
            if channel == "linkedin_note" and step != "initial":
                continue
            pairs.append((channel, step))
    return pairs


# ---------------------------------------------------------------- settings


def generation_config(session: Session) -> dict:
    return agencies.get_config(session)


# ---------------------------------------------------------------- job creation


@dataclass
class GenerationParams:
    channels: list[str]
    steps: list[str]
    contacts: str = "primary"  # "primary" | "all"
    variants: int = 1
    skip_without_description: bool = True
    regenerate_message_id: int | None = None
    model: str | None = None  # overrides the per channel+step defaults for the whole job
    offer: str = "auto"  # "auto", "all" or a partnership model key

    def to_dict(self) -> dict:
        return {
            "channels": self.channels,
            "steps": self.steps,
            "contacts": self.contacts,
            "variants": self.variants,
            "skip_without_description": self.skip_without_description,
            "regenerate_message_id": self.regenerate_message_id,
            "model": self.model,
            "offer": self.offer,
        }


def model_options(session: Session) -> list[str]:
    """Models that already produced messages, for the drafts filter."""
    rows = session.scalars(
        select(OutreachMessage.agent_model).where(OutreachMessage.agent_model.is_not(None)).distinct()
    ).all()
    return sorted(rows)


def _skip_reason(agency: PartnerAgency, params: GenerationParams) -> str | None:
    if agency.stage in NO_GENERATION_STAGES:
        return f"stage is {agency.stage.replace('_', ' ')}"
    if params.skip_without_description and not (agency.description or "").strip():
        return "no description"
    return None


def preview(session: Session, agency_ids: list[int], skip_without_description: bool, contacts: str = "primary") -> dict:
    """What a job would do with this selection, including where the initial emails would go."""
    rows = session.scalars(select(PartnerAgency).where(PartnerAgency.id.in_(agency_ids))).all()
    params = GenerationParams(
        channels=["email"], steps=["initial"], contacts=contacts, skip_without_description=skip_without_description
    )
    without_description = sum(1 for row in rows if not (row.description or "").strip())
    blocked = sum(1 for row in rows if row.stage in NO_GENERATION_STAGES)
    processed = [row for row in rows if _skip_reason(row, params) is None]
    to_contact = to_general = no_address = 0
    for row in processed:
        for contact in _contacts_for(row, params.contacts):
            address, is_general = agencies.email_recipient(row, contact)
            if address is None:
                no_address += 1
            elif is_general:
                to_general += 1
            else:
                to_contact += 1
    return {
        "total": len(rows),
        "without_description": without_description,
        "blocked_stage": blocked,
        "to_process": len(processed),
        "emails_to_contact": to_contact,
        "emails_to_general": to_general,
        "emails_without_address": no_address,
    }


def create_job(session: Session, agency_ids: list[int], params: GenerationParams, provider: str) -> PartnerGenerationJob:
    if not params.channels or any(channel not in CHANNELS for channel in params.channels):
        raise HTTPException(status_code=422, detail="Choose at least one valid channel")
    if not params.steps or any(step not in GENERATION_STEPS for step in params.steps):
        raise HTTPException(status_code=422, detail="Choose at least one valid step")
    if not 1 <= params.variants <= 3:
        raise HTTPException(status_code=422, detail="Variants must be between 1 and 3")
    if params.contacts not in ("primary", "all"):
        raise HTTPException(status_code=422, detail="contacts must be 'primary' or 'all'")
    agent = resolve_agent(session, provider)  # fail fast when the provider is not configured
    _check_job_models(session, agent, params)
    try:
        params.offer = check_offer_mode(generation_config(session), params.offer)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    ids = list(dict.fromkeys(agency_ids))
    rows = {row.id: row for row in session.scalars(select(PartnerAgency).where(PartnerAgency.id.in_(ids))).all()}
    items = []
    for agency_id in ids:
        agency = rows.get(agency_id)
        if agency is None:
            continue
        reason = _skip_reason(agency, params)
        items.append(
            {"agency_id": agency_id, "name": agency.name, "status": "skipped" if reason else "pending", "reason": reason, "errors": [], "created": 0}
        )
    if not items:
        raise HTTPException(status_code=422, detail="No agencies to generate for")
    job = PartnerGenerationJob(status="queued", provider=provider, params=params.to_dict(), items=items)
    _recount(job, items)
    if job.total == 0:
        job.status = "completed"
        job.finished_at = _now()
    session.add(job)
    session.flush()
    return job


def _check_job_models(session: Session, agent: ResolvedAgent, params: GenerationParams) -> None:
    """Validate the chosen model and make sure every planned message has one (422 otherwise)."""
    config = generation_config(session)
    try:
        params.model = check_model(agent.kind, params.model)
        for channel, step in _planned_slots(params):
            model_for(agent.kind, channel, step, override=params.model, config=config, fallback=agent.model)
    except AIProviderError as exc:
        hint = " Pick a model in the dialog or set defaults in Settings → Partner Outreach." if exc.error_type == "model_required" else ""
        raise HTTPException(status_code=422, detail=exc.message + hint) from exc


def create_regenerate_job(
    session: Session, message_id: int, provider: str | None, model: str | None = None
) -> PartnerGenerationJob:
    message = session.get(OutreachMessage, message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    if message.status not in EDITABLE_STATUSES and message.status != "failed":
        raise HTTPException(status_code=409, detail=f"A {message.status} message cannot be regenerated")
    if message.sequence_step not in GENERATION_STEPS:
        raise HTTPException(status_code=422, detail="Custom messages cannot be regenerated")
    kind = provider or message.agent_provider or generation_config(session).get("default_provider") or "cursor"
    agent = resolve_agent(session, kind)
    agency = agencies.get_agency(session, message.agency_id)
    if not (model or "").strip() and kind == message.agent_provider:
        model = message.agent_model  # same model as before, so variants stay comparable
    params = GenerationParams(
        channels=[message.channel],
        steps=[message.sequence_step],
        variants=1,
        skip_without_description=False,
        regenerate_message_id=message.id,
        model=model,
    )
    _check_job_models(session, agent, params)
    items = [{"agency_id": agency.id, "name": agency.name, "status": "pending", "reason": None, "errors": [], "created": 0}]
    job = PartnerGenerationJob(status="queued", provider=kind, params=params.to_dict(), items=items)
    _recount(job, items)
    session.add(job)
    session.flush()
    return job


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _recount(job: PartnerGenerationJob, items: list[dict]) -> None:
    job.items = [dict(item) for item in items]  # reassign so the JSON column is saved
    job.skipped_count = sum(1 for item in items if item["status"] == "skipped")
    job.total = len(items) - job.skipped_count
    job.done_count = sum(1 for item in items if item["status"] in ("done", "partial", "failed"))
    job.failed_count = sum(1 for item in items if item["status"] in ("failed", "partial"))
    job.messages_created = sum(int(item.get("created") or 0) for item in items)


def reconcile_stale(session: Session, job: PartnerGenerationJob) -> None:
    updated = job.updated_at or job.created_at
    if updated is None:
        return
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    age = _now() - updated
    if (job.status == "running" and age > STALE_RUNNING) or (job.status == "queued" and age > STALE_QUEUED):
        items = [dict(item) for item in job.items]
        for item in items:
            if item["status"] in ("pending", "running"):
                item["status"] = "failed"
                item["errors"] = [*item.get("errors", []), "The worker stopped before this agency was processed."]
        _recount(job, items)
        job.status = "failed"
        job.error = "The generation worker stopped responding. Start it again with the same selection."
        job.finished_at = _now()
        session.flush()


# ---------------------------------------------------------------- generation for one agency


@dataclass
class AgencyOutcome:
    created: int = 0
    attempted: int = 0
    errors: list[str] = field(default_factory=list)
    cost: Decimal = Decimal("0")
    notes: list[str] = field(default_factory=list)


def _contacts_for(agency: PartnerAgency, mode: str) -> list[AgencyContact | None]:
    usable = [contact for contact in agency.contacts if not contact.do_not_contact]
    if not agency.contacts:
        return [None]  # no named contact: write to the team
    if not usable:
        return []
    if mode == "all":
        return usable
    primary = next((contact for contact in usable if contact.is_primary), None)
    return [primary or usable[0]]


def _history(session: Session, agency_id: int, contact_id: int | None, channel: str, exclude_id: int | None) -> list[dict]:
    """Earlier messages for context: everything sent to the agency, plus this thread's drafts."""
    stmt = select(OutreachMessage).where(OutreachMessage.agency_id == agency_id)
    if exclude_id:
        stmt = stmt.where(OutreachMessage.id != exclude_id)
    thread = (OutreachMessage.channel == channel) & (
        OutreachMessage.contact_id.is_(None) if contact_id is None else OutreachMessage.contact_id == contact_id
    )
    stmt = stmt.where(or_(OutreachMessage.status == "sent", thread & OutreachMessage.status.in_(("draft", "approved", "scheduled"))))
    rows = session.scalars(stmt.order_by(OutreachMessage.created_at, OutreachMessage.id)).all()
    # Keep one variant per thread step (the first) so the context stays short.
    seen: set[tuple] = set()
    history = []
    for row in rows:
        key = (row.channel, row.sequence_step, row.contact_id, row.status == "sent")
        if row.status != "sent" and key in seen:
            continue
        seen.add(key)
        history.append(
            {
                "channel": row.channel,
                "step": row.sequence_step,
                "status": row.status,
                "subject": row.subject,
                "body": row.body,
                "sent_at": row.sent_at.isoformat() if row.sent_at else None,
                "offer_emphasis": row.offer_emphasis,
            }
        )
    return history[-8:]


def _units(agency: PartnerAgency, params: GenerationParams) -> tuple[list[tuple], list[str]]:
    units, notes = [], []
    contacts = _contacts_for(agency, params.contacts)
    if not contacts:
        return [], ["every contact is marked do-not-contact"]
    for contact in contacts:
        for channel in params.channels:
            if channel == "email" and agencies.email_recipient(agency, contact)[0] is None:
                who = f" for {contact.full_name}" if contact is not None else ""
                notes.append(f"email skipped{who}: no contact email or general email")
                continue
            if channel != "email" and contact is None:
                notes.append(f"{channel} skipped: needs a named contact")
                continue
            for step in params.steps:
                if channel == "linkedin_note" and step != "initial":
                    continue  # a connection note is sent once
                units.append((contact, channel, step))
    return units, notes


def generate_for_agency(
    session: Session,
    agency_id: int,
    params: GenerationParams,
    agent: ResolvedAgent,
    config: dict,
) -> AgencyOutcome:
    outcome = AgencyOutcome()
    agency = session.get(PartnerAgency, agency_id)
    if agency is None:
        outcome.errors.append("Agency was deleted")
        return outcome
    target = session.get(OutreachMessage, params.regenerate_message_id) if params.regenerate_message_id else None
    if params.regenerate_message_id and target is None:
        outcome.errors.append("Message was deleted")
        return outcome
    if target is not None:
        units = [(target.contact, target.channel, target.sequence_step)]
    else:
        units, outcome.notes = _units(agency, params)
    opt_out = config.get("opt_out_line") or OPT_OUT_LINE
    for contact, channel, step in units:
        outcome.attempted += 1
        who = contact.full_name if contact else "team"
        try:
            model = model_for(agent.kind, channel, step, override=params.model, config=config, fallback=agent.model)
        except AIProviderError as exc:
            outcome.errors.append(f"{channel}/{step} for {who}: {exc.message}")
            continue
        history = _history(session, agency.id, contact.id if contact else None, channel, target.id if target else None)
        try:
            offer_mode = check_offer_mode(config, params.offer)
        except ValueError:
            offer_mode = "auto"  # the format was disabled after the job started
        previous_lead = next(
            (item["offer_emphasis"] for item in history if item["channel"] == "email" and item["step"] == "initial" and item.get("offer_emphasis")),
            None,
        )
        to_general = channel == "email" and agencies.email_recipient(agency, contact)[1]
        offer_keys = emphasis_keys(config, offer_mode, channel)
        default_lead = forced_lead(config, offer_mode, agency) if offer_keys else None
        prompt_args = dict(
            agency=agency,
            contact=contact,
            to_general_inbox=to_general,
            channel=channel,
            step=step,
            previous_messages=history,
            variants=1 if target is not None else params.variants,
            offer_mode=offer_mode,
            previous_lead=previous_lead,
        )
        drafts, error = _generate_unit(agent, config, model, offer_keys, prompt_args, outcome, agency.id, opt_out)
        if not drafts:
            outcome.errors.append(f"{channel}/{step} for {who}: {error}")
            continue
        if target is not None:
            _store(target, drafts[0], agent.kind, model, offer_keys, default_lead)
            target.status = "draft"
            target.error = None
            outcome.created += 1
        else:
            next_variant = _next_variant(session, agency.id, contact.id if contact else None, channel, step)
            for offset, draft in enumerate(drafts):
                message = OutreachMessage(
                    agency_id=agency.id,
                    contact_id=contact.id if contact else None,
                    channel=channel,
                    sequence_step=step,
                    variant_no=next_variant + offset,
                    status="draft",
                    body="",
                    warnings=[],
                )
                _store(message, draft, agent.kind, model, offer_keys, default_lead)
                session.add(message)
                outcome.created += 1
        session.flush()  # later steps see these drafts as history
    session.commit()
    return outcome


@dataclass
class Draft:
    """One finished variant: the text after the Humanize pass and the checks, plus the original."""

    item: dict  # the agent's variant (personalization note, offer emphasis, ...)
    subject: str | None
    body: str
    warnings: list[str]
    original_subject: str | None = None
    original_body: str | None = None
    humanize_model: str | None = None
    cost: Decimal = Decimal("0")

    @property
    def violations(self) -> list[str]:
        return [item for item in self.warnings if is_violation(item)]


def _generate_unit(
    agent: ResolvedAgent,
    config: dict,
    model: str | None,
    offer_keys: list[str],
    prompt_args: dict,
    outcome: AgencyOutcome,
    agency_id: int,
    opt_out: str,
) -> tuple[list[Draft], str | None]:
    """Generate, humanize and check one message (all its variants).

    When a variant breaks a text rule (dashes, banned phrases, ...), the message is generated
    once more with the broken rules named; if that attempt still breaks them or fails, the
    variants keep the warnings. Returns (drafts, error).
    """
    channel, step = prompt_args["channel"], prompt_args["step"]
    feedback: str | None = None
    kept: list[Draft] = []
    for attempt in (1, 2):
        system, user = build_prompt(config, feedback=feedback, **prompt_args)
        result = agent.provider.generate(
            user,
            GenerateOptions(system=system, json_schema=message_schema(channel, offer_keys), model=model, timeout_sec=agent.timeout_sec),
        )
        cost = Decimal(str(result.cost_usd)) if result.cost_usd else Decimal("0")
        outcome.cost += cost
        if result.cost_usd:
            log.info(
                "partner generation cost agency=%s channel=%s step=%s model=%s attempt=%s cost_usd=%.4f",
                agency_id, channel, step, model, attempt, result.cost_usd,
            )
        variants = (result.structured or {}).get("variants") or [] if result.ok else []
        variants = [item for item in variants if isinstance(item, dict) and str(item.get("body") or "").strip()]
        variants = variants[: prompt_args["variants"]]
        if not variants:
            if not kept:
                return [], (result.error if not result.ok else "the agent returned no message")
            for draft in kept:  # the failed retry still cost something
                draft.cost += cost / len(kept)
            return kept, None
        share = cost / len(variants)
        drafts = [
            _finish(agent, config, model, item, channel, step, opt_out, share, feedback, outcome, agency_id)
            for item in variants
        ]
        if kept:  # the first attempt's cost stays with the message
            earlier = sum((old.cost for old in kept), Decimal("0"))
            for draft in drafts:
                draft.cost += earlier / len(drafts)
        broken = sorted({item for draft in drafts for item in draft.violations})
        if not broken or attempt == 2:
            return drafts, None
        kept = drafts
        feedback = describe(broken)
    return kept, None


def _finish(
    agent: ResolvedAgent,
    config: dict,
    model: str | None,
    item: dict,
    channel: str,
    step: str,
    opt_out: str,
    cost: Decimal,
    feedback: str | None,
    outcome: AgencyOutcome,
    agency_id: int,
) -> Draft:
    """Typography fix, the Humanize pass (if enabled), then the checks."""
    subject = fix_typography(str(item.get("subject") or "")).strip() or None
    body = fix_typography(str(item.get("body") or "")).strip()
    draft = Draft(item=item, subject=subject, body=body, warnings=[], cost=cost)
    extra: list[str] = []
    if humanize_enabled(config):
        try:
            pass_model = check_model(agent.kind, humanize_model(config, agent.kind, model))
        except AIProviderError as exc:
            pass_model, extra = None, ["humanize_failed"]
            log.warning("humanize skipped agency=%s: %s", agency_id, exc.message)
        if pass_model or not extra:
            result = humanize(
                agent.provider,
                config,
                channel=channel,
                step=step,
                subject=subject,
                body=body,
                model=pass_model,
                timeout_sec=agent.timeout_sec,
                opt_out_line=opt_out if channel == "email" and step == "initial" else None,
                feedback=feedback,
            )
            if result.cost_usd:
                draft.cost += Decimal(str(result.cost_usd))
                outcome.cost += Decimal(str(result.cost_usd))
                log.info(
                    "partner humanize cost agency=%s channel=%s step=%s model=%s cost_usd=%.4f",
                    agency_id, channel, step, pass_model, result.cost_usd,
                )
            if result.error:
                extra.append("humanize_failed")
                log.warning("humanize failed agency=%s channel=%s step=%s: %s", agency_id, channel, step, result.error[:200])
            elif result.rejected:
                extra.append("humanize_rejected")
                log.info("humanize rejected agency=%s channel=%s step=%s: %s", agency_id, channel, step, result.rejected)
            else:
                draft.original_subject, draft.original_body = subject, body
                draft.subject, draft.body = result.subject, result.body
                draft.humanize_model = pass_model
    draft.subject, draft.body, warnings = check_message(
        channel=channel,
        step=step,
        subject=draft.subject,
        body=draft.body,
        opt_out_line=opt_out,
        phrases=banned_phrases(config),
        signature=signature_for(config),
        company_name=company_name(config),
    )
    draft.warnings = [*warnings, *extra]
    return draft


def _store(
    message: OutreachMessage, draft: Draft, provider: str, model: str | None, offer_keys: list[str], default_lead: str | None
) -> None:
    item = draft.item
    message.subject = draft.subject
    message.body = draft.body
    message.warnings = draft.warnings
    message.original_subject = draft.original_subject
    message.original_body = draft.original_body
    message.humanize_model = draft.humanize_model
    message.low_personalization = bool(item.get("low_personalization"))
    message.personalization_note = (str(item.get("personalization_note") or "").strip() or None)
    message.agent_provider = provider
    message.agent_model = model
    message.offer_emphasis = _emphasis(item, offer_keys, default_lead)
    message.generation_cost_usd = draft.cost.quantize(Decimal("0.0001")) if draft.cost else None


def _emphasis(item: dict, keys: list[str], default: str | None) -> str | None:
    """The lead format the agent reported, if it is one it was allowed to choose; else the planned lead."""
    value = str(item.get("offer_emphasis") or "").strip()
    return value if value in keys else default


def _next_variant(session: Session, agency_id: int, contact_id: int | None, channel: str, step: str) -> int:
    stmt = select(func.max(OutreachMessage.variant_no)).where(
        OutreachMessage.agency_id == agency_id,
        OutreachMessage.channel == channel,
        OutreachMessage.sequence_step == step,
        OutreachMessage.contact_id.is_(None) if contact_id is None else OutreachMessage.contact_id == contact_id,
    )
    return int(session.scalar(stmt) or 0) + 1


# ---------------------------------------------------------------- job execution

SessionFactory = Callable[[], Session]


def execute_job(
    job_id: int,
    session_factory: SessionFactory,
    *,
    agent_override: ResolvedAgent | None = None,
) -> PartnerGenerationJob | None:
    """Run a job to completion. Each agency gets its own session; this one tracks progress.

    Returns the job detached from its (closed) session with every attribute loaded.
    """
    session = session_factory()
    try:
        job = _execute(session, job_id, session_factory, agent_override)
        if job is not None:
            session.refresh(job)
            session.expunge(job)
        return job
    finally:
        session.close()


def _execute(
    session: Session,
    job_id: int,
    session_factory: SessionFactory,
    agent_override: ResolvedAgent | None,
) -> PartnerGenerationJob | None:
    job = session.get(PartnerGenerationJob, job_id)
    if job is None or job.status not in ("queued", "running"):
        return job
    items = [dict(item) for item in job.items]
    params = GenerationParams(**{key: value for key, value in (job.params or {}).items() if key in GenerationParams.__dataclass_fields__})
    config = generation_config(session)
    try:
        agent = agent_override or resolve_agent(session, job.provider)
    except HTTPException as exc:
        for item in items:
            if item["status"] == "pending":
                item["status"] = "failed"
                item["errors"] = [str(exc.detail)]
        _recount(job, items)
        job.status = "failed"
        job.error = str(exc.detail)
        job.finished_at = _now()
        session.commit()
        return job
    job.status = "running"
    job.error = None
    session.commit()

    pending = [item for item in items if item["status"] == "pending"]
    concurrency = max(1, min(int(config.get("generation_concurrency") or 2), 8))
    total_cost = Decimal(str(job.cost_usd or 0))

    def work(agency_id: int) -> AgencyOutcome:
        worker_session = session_factory()
        try:
            return generate_for_agency(worker_session, agency_id, params, agent, config)
        except Exception as exc:  # one agency must never stop the batch
            worker_session.rollback()
            log.exception("partner generation failed for agency %s", agency_id)
            return AgencyOutcome(attempted=1, errors=[f"Unexpected error: {str(exc)[:300]}"])
        finally:
            worker_session.close()

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {}
        for item in pending:
            item["status"] = "running"
            futures[pool.submit(work, item["agency_id"])] = item
        _recount(job, items)
        session.commit()
        for future in as_completed(futures):
            item = futures[future]
            outcome = future.result()
            item["created"] = outcome.created
            item["errors"] = outcome.errors[:20]
            item["notes"] = outcome.notes[:20]
            if outcome.errors and outcome.created == 0:
                item["status"] = "failed"
            elif outcome.errors:
                item["status"] = "partial"
            elif outcome.created == 0:
                item["status"] = "skipped"
                item["reason"] = "; ".join(outcome.notes) or "nothing to generate"
            else:
                item["status"] = "done"
            total_cost += outcome.cost
            job.cost_usd = total_cost.quantize(Decimal("0.0001")) if total_cost else None
            _recount(job, items)
            session.commit()

    processed = [item for item in items if item["status"] != "skipped"]
    all_failed = bool(processed) and all(item["status"] == "failed" for item in processed)
    job.status = "failed" if all_failed else "completed"
    if job.failed_count:
        job.error = f"{job.failed_count} of {job.total} agencies had errors."
    job.finished_at = _now()
    session.commit()
    return job


def mark_dispatch_failure(session: Session, job: PartnerGenerationJob, message: str) -> None:
    items = [dict(item) for item in job.items]
    for item in items:
        if item["status"] == "pending":
            item["status"] = "failed"
            item["errors"] = [message]
    _recount(job, items)
    job.status = "failed"
    job.error = message
    job.finished_at = _now()


def job_out(job: PartnerGenerationJob) -> dict:
    return {
        "id": job.id,
        "status": job.status,
        "provider": job.provider,
        "params": dict(job.params or {}),
        "items": list(job.items or []),
        "total": job.total,
        "done": job.done_count,
        "failed": job.failed_count,
        "skipped": job.skipped_count,
        "messages_created": job.messages_created,
        "cost_usd": float(job.cost_usd) if job.cost_usd is not None else None,
        "error": job.error,
        "created_at": job.created_at,
        "finished_at": job.finished_at,
    }


# ---------------------------------------------------------------- drafts


def get_message(session: Session, message_id: int) -> OutreachMessage:
    row = session.get(OutreachMessage, message_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Message not found")
    return row


def edit_message(session: Session, message: OutreachMessage, subject: str | None, body: str | None) -> OutreachMessage:
    if message.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=409, detail=f"A {message.status} message cannot be edited")
    config = generation_config(session)
    opt_out = config.get("opt_out_line") or OPT_OUT_LINE
    new_subject, new_body, warnings = check_message(
        channel=message.channel,
        step=message.sequence_step,
        subject=subject if subject is not None else message.subject,
        body=body if body is not None else message.body,
        opt_out_line=opt_out,
        phrases=banned_phrases(config),
        signature=signature_for(config),
        company_name=company_name(config),
    )
    message.subject = new_subject
    message.body = new_body
    message.warnings = warnings
    if message.status == "approved":
        message.status = "draft"  # edited text needs approval again
    session.flush()
    return message


def approve(session: Session, message: OutreachMessage) -> None:
    if message.status == "approved":
        return
    if message.status != "draft":
        raise HTTPException(status_code=409, detail=f"Only drafts can be approved (this one is {message.status})")
    if is_blocking(message.warnings):
        raise HTTPException(status_code=422, detail="Fix the draft first: " + ", ".join(sorted(set(message.warnings))))
    message.status = "approved"


EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MANUAL_SENT_STATUSES = frozenset({"draft", "approved"})


def follow_up_interval(config: dict, step: str) -> int:
    intervals = {**DEFAULT_FOLLOW_UP_INTERVALS, **(config.get("follow_up_intervals") or {})}
    return int(intervals[step])


def mark_sent_manually(
    session: Session, message: OutreachMessage, sent_at: datetime | None, from_address: str | None
) -> OutreachMessage:
    """Record a message the user sent by hand (own mailbox or LinkedIn).

    The message becomes "sent" with the date and, for email, the sender address. The agency
    moves forward to the stage of this step (never back), last_contacted_at is updated, and an
    email sets next_action_at to the date of the next follow-up from the interval settings.
    """
    if message.status not in MANUAL_SENT_STATUSES:
        raise HTTPException(status_code=409, detail=f"A {message.status} message cannot be marked as sent")
    now = _now()
    sent_at = sent_at or now
    if sent_at.tzinfo is None:
        sent_at = sent_at.replace(tzinfo=timezone.utc)
    if sent_at > now + timedelta(minutes=5):
        raise HTTPException(status_code=422, detail="The sending date cannot be in the future")
    sender = (from_address or "").strip()
    if message.channel == "email":
        if not EMAIL_RE.fullmatch(sender):
            raise HTTPException(status_code=422, detail="Enter the address the email was sent from")
    else:
        sender = ""
    agency = message.agency
    config = generation_config(session)
    recipient = agencies.email_recipient(agency, message.contact)[0] if message.channel == "email" else None

    message.status = "sent"
    message.sent_at = sent_at
    message.sender_mailbox = sender or None
    message.error = None
    agencies.add_activity(
        session,
        agency,
        SENT_ACTIVITY[message.channel],
        message.subject,
        contact_id=message.contact_id,
        payload={
            "message_id": message.id,
            "step": message.sequence_step,
            "manual": True,
            "sent_at": sent_at.isoformat(),
            **({"from": sender, "to": recipient} if message.channel == "email" else {}),
        },
    )
    target = STEP_STAGES.get(message.sequence_step)
    if (
        target
        and agency.stage in SEQUENCE_STAGES
        and SEQUENCE_STAGES.index(agency.stage) < SEQUENCE_STAGES.index(target)
    ):
        agencies.change_stage(session, agency, target, source="manual_send", contact_id=message.contact_id)
    last = agency.last_contacted_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    if last is None or sent_at > last:
        agency.last_contacted_at = sent_at
    next_step = {"initial": "follow_up_1", "follow_up_1": "follow_up_2"}.get(message.sequence_step)
    if message.channel == "email" and next_step:
        agency.next_action_at = sent_at + timedelta(days=follow_up_interval(config, next_step))
    session.flush()
    return message


def bulk_approve(session: Session, ids: list[int]) -> dict:
    approved, blocked, skipped = 0, [], 0
    for message in session.scalars(select(OutreachMessage).where(OutreachMessage.id.in_(ids))).all():
        if message.status == "approved":
            continue
        if message.status != "draft":
            skipped += 1
            continue
        if is_blocking(message.warnings):
            blocked.append(message.id)
            continue
        message.status = "approved"
        approved += 1
    session.flush()
    return {"approved": approved, "blocked": blocked, "skipped": skipped}


def delete_messages(session: Session, ids: list[int]) -> int:
    rows = session.scalars(select(OutreachMessage).where(OutreachMessage.id.in_(ids))).all()
    deleted = 0
    for row in rows:
        if row.status in ("sent", "sending"):
            continue  # keep the record of what was sent
        session.delete(row)
        deleted += 1
    session.flush()
    return deleted


def list_messages(
    session: Session,
    *,
    status: str | None,
    channel: str | None,
    step: str | None,
    provider: str | None,
    agency_id: int | None,
    model: str | None = None,
    q: str | None,
    page: int,
    page_size: int,
) -> tuple[list[tuple[OutreachMessage, PartnerAgency]], int]:
    stmt = select(OutreachMessage, PartnerAgency).join(PartnerAgency, PartnerAgency.id == OutreachMessage.agency_id)
    if status:
        stmt = stmt.where(OutreachMessage.status == status)
    if channel:
        stmt = stmt.where(OutreachMessage.channel == channel)
    if step:
        stmt = stmt.where(OutreachMessage.sequence_step == step)
    if provider:
        stmt = stmt.where(OutreachMessage.agent_provider == provider)
    if agency_id:
        stmt = stmt.where(OutreachMessage.agency_id == agency_id)
    if model:
        stmt = stmt.where(OutreachMessage.agent_model == model)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(PartnerAgency.name.ilike(like), OutreachMessage.body.ilike(like), OutreachMessage.subject.ilike(like)))
    total = int(session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = session.execute(
        stmt.order_by(
            PartnerAgency.name,
            OutreachMessage.agency_id,
            case({value: index for index, value in enumerate(CHANNELS)}, value=OutreachMessage.channel),
            case({value: index for index, value in enumerate(SEQUENCE_STEPS)}, value=OutreachMessage.sequence_step),
            OutreachMessage.contact_id,
            OutreachMessage.variant_no,
            OutreachMessage.id,
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [(row[0], row[1]) for row in rows], total

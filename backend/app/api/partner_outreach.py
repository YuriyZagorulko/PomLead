"""Partner outreach API: message generation jobs, drafts review, section settings.

Registered before the agencies router so these fixed paths win over /{agency_id}.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.partner_agencies import PartnerGenerationJob
from app.schemas.partner_agencies import (
    DraftOut,
    DraftPage,
    GenerateIn,
    GeneratePreviewIn,
    JobOut,
    MarkSentIn,
    MessageEditIn,
    MessageIds,
    MessageOut,
    PartnerSettingsIn,
    PartnerSettingsOut,
    ProviderModels,
    RegenerateIn,
)
from app.services import partner_agencies as agencies
from app.services import partner_generation as gen
from app.core.partner_enums import DEFAULT_FOLLOW_UP_INTERVALS
from app.services import partner_offers as offers
from app.services.partner_humanize import DEFAULT_HUMANIZE_MODELS, humanize_enabled
from app.services.partner_text import DEFAULT_BANNED_PHRASES, banned_phrases
from app.services.partner_prompt import (
    DEFAULT_CHANNEL_RULES,
    DEFAULT_GENERAL_RULES,
    DEFAULT_OFFER,
    DEFAULT_PROMPT_TEMPLATE,
    OPT_OUT_LINE,
    WARNING_LABELS,
    is_blocking,
)

router = APIRouter(prefix="/partner-agencies", tags=["partner-outreach"])


# ---------------------------------------------------------------- settings


def _settings_out(config: dict) -> PartnerSettingsOut:
    """Effective values (stored or default) so the UI can show and edit them."""
    offer = {**DEFAULT_OFFER, **{key: value for key, value in (config.get("offer") or {}).items() if value is not None}}
    return PartnerSettingsOut(
        restricted_email_countries=config["restricted_email_countries"],
        default_provider=config.get("default_provider") or "cursor",
        generation_concurrency=int(config.get("generation_concurrency") or 2),
        offer={key: str(value or "") for key, value in offer.items()},
        prompt_template=config.get("prompt_template") or DEFAULT_PROMPT_TEMPLATE,
        general_rules=config.get("general_rules") or DEFAULT_GENERAL_RULES,
        channel_rules={**DEFAULT_CHANNEL_RULES, **{k: v for k, v in (config.get("channel_rules") or {}).items() if v}},
        opt_out_line=config.get("opt_out_line") or OPT_OUT_LINE,
        default_models={
            provider: dict((config.get("default_models") or {}).get(provider) or {}) for provider in ("claude_code", "cursor")
        },
        partnership_models=offers.configured_models(config),
        humanize_enabled=humanize_enabled(config),
        humanize_models={**DEFAULT_HUMANIZE_MODELS, **(config.get("humanize_models") or {})},
        signature=config.get("signature") or "",
        banned_phrases=banned_phrases(config),
        follow_up_intervals={**DEFAULT_FOLLOW_UP_INTERVALS, **(config.get("follow_up_intervals") or {})},
        defaults={
            "follow_up_intervals": DEFAULT_FOLLOW_UP_INTERVALS,
            "humanize_models": DEFAULT_HUMANIZE_MODELS,
            "banned_phrases": DEFAULT_BANNED_PHRASES,
            "partnership_models": offers.default_models(),
            "offer": DEFAULT_OFFER,
            "prompt_template": DEFAULT_PROMPT_TEMPLATE,
            "general_rules": DEFAULT_GENERAL_RULES,
            "channel_rules": DEFAULT_CHANNEL_RULES,
            "opt_out_line": OPT_OUT_LINE,
            "warning_labels": WARNING_LABELS,
        },
    )


@router.get("/settings", response_model=PartnerSettingsOut)
async def get_settings(session: AsyncSession = Depends(get_db)) -> PartnerSettingsOut:
    return _settings_out(await session.run_sync(agencies.get_config))


@router.put("/settings", response_model=PartnerSettingsOut)
async def put_settings(body: PartnerSettingsIn, session: AsyncSession = Depends(get_db)) -> PartnerSettingsOut:
    changes = body.model_dump(exclude_unset=True)
    if "offer" in changes and changes["offer"] is not None:
        changes["offer"] = {key: (value or "").strip() for key, value in changes["offer"].items()}
    if "channel_rules" in changes and changes["channel_rules"] is not None:
        # Store only rules that differ from the defaults, so default improvements still apply.
        changes["channel_rules"] = {
            key: text for key, text in changes["channel_rules"].items() if text.strip() and text.strip() != DEFAULT_CHANNEL_RULES.get(key, "").strip()
        }
    for key, default in (("prompt_template", DEFAULT_PROMPT_TEMPLATE), ("general_rules", DEFAULT_GENERAL_RULES), ("opt_out_line", OPT_OUT_LINE)):
        if key in changes and changes[key] is not None and changes[key].strip() == default.strip():
            changes[key] = ""
    if changes.get("partnership_models") is not None:
        # Unchanged defaults are stored as [] so later improvements of the defaults still apply.
        if changes["partnership_models"] == offers.validate_models(offers.default_models()):
            changes["partnership_models"] = []
    clear: tuple[str, ...] = ()
    if changes.get("banned_phrases") is not None and changes["banned_phrases"] == DEFAULT_BANNED_PHRASES:
        # The unchanged default list is not stored, so later improvements of it still apply.
        changes["banned_phrases"] = None
        clear = ("banned_phrases",)
    if changes.get("signature") is not None:
        changes["signature"] = changes["signature"].strip()
    config = await session.run_sync(lambda sync: agencies.update_config(sync, changes, clear=clear))
    return _settings_out(config)


# ---------------------------------------------------------------- models


@router.get("/models", response_model=list[ProviderModels])
async def provider_models(session: AsyncSession = Depends(get_db)) -> list[ProviderModels]:
    """Models to choose from per agent: fixed aliases for Claude Code, the live list for Cursor."""
    from app.ai.providers.claude_code_provider import CLAUDE_CODE_MODELS
    from app.services.ai_configurations import list_configuration_models

    def pick(sync):
        return {
            kind: (row.id, row.name, gen.configuration_model(row)) if row else None
            for kind in ("claude_code", "cursor")
            for row in [gen.pick_configuration(sync, kind)]
        }

    picked = await session.run_sync(pick)
    out = []
    claude = picked["claude_code"]
    out.append(
        ProviderModels(
            provider="claude_code",
            configured=claude is not None,
            configuration_name=claude[1] if claude else None,
            configuration_model=claude[2] if claude else None,
            models=[{"id": m.id, "name": m.name} for m in CLAUDE_CODE_MODELS],
        )
    )
    cursor = picked["cursor"]
    models: list[dict[str, str]] = []
    error = None
    if cursor is not None:
        try:
            listed = await list_configuration_models(session, cursor[0])
            models = [{"id": m.id, "name": m.name} for m in listed.models]
            if not models:
                error = listed.message or "Cursor returned no models."
        except HTTPException as exc:
            detail = exc.detail
            error = detail.get("message") if isinstance(detail, dict) else str(detail)
    out.append(
        ProviderModels(
            provider="cursor",
            configured=cursor is not None,
            configuration_name=cursor[1] if cursor else None,
            configuration_model=cursor[2] if cursor else None,
            models=models,
            error=error,
        )
    )
    return out


# ---------------------------------------------------------------- generation


@router.post("/generation/preview")
async def generation_preview(body: GeneratePreviewIn, session: AsyncSession = Depends(get_db)) -> dict:
    return await session.run_sync(lambda sync: gen.preview(sync, body.agency_ids, body.skip_without_description, body.contacts))


def _queue(sync, job: PartnerGenerationJob) -> dict:
    from app.tasks.partner_agencies import run_partner_generation_job

    job_id = job.id
    sync.commit()
    job = sync.get(PartnerGenerationJob, job_id)
    if job.status == "queued":
        try:
            queued = run_partner_generation_job.delay(job.id)
        except Exception as exc:
            gen.mark_dispatch_failure(sync, job, "The background queue is unavailable. Is pomlead-celery-worker running?")
            sync.commit()
            raise HTTPException(status_code=503, detail="The background queue is unavailable") from exc
        job.celery_task_id = queued.id
        sync.commit()
    return gen.job_out(job)


@router.post("/generation-jobs", response_model=JobOut, status_code=201)
async def start_generation(body: GenerateIn, session: AsyncSession = Depends(get_db)) -> JobOut:
    def work(sync):
        provider = body.provider or agencies.get_config(sync).get("default_provider") or "cursor"
        params = gen.GenerationParams(
            channels=list(dict.fromkeys(body.channels)),
            steps=[step for step in gen.GENERATION_STEPS if step in body.steps],
            contacts=body.contacts,
            variants=body.variants,
            skip_without_description=body.skip_without_description,
            model=(body.model or "").strip() or None,
            offer=body.offer,
        )
        return _queue(sync, gen.create_job(sync, body.agency_ids, params, provider))

    return JobOut(**await session.run_sync(work))


@router.get("/generation-jobs", response_model=list[JobOut])
async def recent_jobs(limit: int = Query(10, ge=1, le=50), session: AsyncSession = Depends(get_db)) -> list[JobOut]:
    def work(sync):
        rows = sync.scalars(select(PartnerGenerationJob).order_by(PartnerGenerationJob.id.desc()).limit(limit)).all()
        for row in rows:
            gen.reconcile_stale(sync, row)
        return [JobOut(**gen.job_out(row)) for row in rows]

    return await session.run_sync(work)


@router.get("/generation-jobs/{job_id}", response_model=JobOut)
async def get_job(job_id: int, session: AsyncSession = Depends(get_db)) -> JobOut:
    def work(sync):
        job = sync.get(PartnerGenerationJob, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        gen.reconcile_stale(sync, job)
        return JobOut(**gen.job_out(job))

    return await session.run_sync(work)


# ---------------------------------------------------------------- drafts & messages


def _draft_out(message, agency) -> DraftOut:
    names = {message.contact.id: message.contact.full_name} if message.contact else {}
    base = agencies.message_out(message, names).model_dump()
    return DraftOut(
        **base,
        agency_name=agency.name,
        agency_stage=agency.stage,
        email_outreach_allowed=agency.email_outreach_allowed,
        blocking=is_blocking(message.warnings),
    )


@router.get("/messages", response_model=DraftPage)
async def list_messages(
    status: str | None = "draft",
    channel: str | None = None,
    step: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    agency_id: int | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
) -> DraftPage:
    def work(sync):
        rows, total = gen.list_messages(
            sync,
            status=status or None,
            channel=channel or None,
            step=step or None,
            provider=provider or None,
            model=model or None,
            agency_id=agency_id,
            q=q or None,
            page=page,
            page_size=page_size,
        )
        return DraftPage(items=[_draft_out(m, a) for m, a in rows], total=total, page=page, page_size=page_size)

    return await session.run_sync(work)


@router.get("/messages/models")
async def message_models(session: AsyncSession = Depends(get_db)) -> list[str]:
    """Models that generated stored messages (for the drafts filter)."""
    return await session.run_sync(gen.model_options)


# Fixed /messages/bulk/* paths must come before /messages/{message_id}/*.
@router.post("/messages/bulk/approve")
async def bulk_approve(body: MessageIds, session: AsyncSession = Depends(get_db)) -> dict:
    return await session.run_sync(lambda sync: gen.bulk_approve(sync, body.ids))


@router.post("/messages/bulk/delete")
async def bulk_delete(body: MessageIds, session: AsyncSession = Depends(get_db)) -> dict:
    return {"deleted": await session.run_sync(lambda sync: gen.delete_messages(sync, body.ids))}


@router.patch("/messages/{message_id}", response_model=MessageOut)
async def edit_message(message_id: int, body: MessageEditIn, session: AsyncSession = Depends(get_db)) -> MessageOut:
    def work(sync):
        message = gen.edit_message(sync, gen.get_message(sync, message_id), body.subject, body.body)
        names = {message.contact.id: message.contact.full_name} if message.contact else {}
        return agencies.message_out(message, names)

    return await session.run_sync(work)


@router.post("/messages/{message_id}/mark-sent", response_model=MessageOut)
async def mark_message_sent(message_id: int, body: MarkSentIn, session: AsyncSession = Depends(get_db)) -> MessageOut:
    """Record a message the user sent by hand. Nothing is sent from here."""

    def work(sync):
        message = gen.mark_sent_manually(sync, gen.get_message(sync, message_id), body.sent_at, body.from_address)
        names = {message.contact.id: message.contact.full_name} if message.contact else {}
        return agencies.message_out(message, names)

    return await session.run_sync(work)


@router.post("/messages/{message_id}/approve", response_model=MessageOut)
async def approve_message(message_id: int, session: AsyncSession = Depends(get_db)) -> MessageOut:
    def work(sync):
        message = gen.get_message(sync, message_id)
        gen.approve(sync, message)
        sync.flush()
        names = {message.contact.id: message.contact.full_name} if message.contact else {}
        return agencies.message_out(message, names)

    return await session.run_sync(work)


@router.post("/messages/{message_id}/unapprove", response_model=MessageOut)
async def unapprove_message(message_id: int, session: AsyncSession = Depends(get_db)) -> MessageOut:
    def work(sync):
        message = gen.get_message(sync, message_id)
        if message.status != "approved":
            raise HTTPException(status_code=409, detail="Only approved messages can be moved back to draft")
        message.status = "draft"
        sync.flush()
        names = {message.contact.id: message.contact.full_name} if message.contact else {}
        return agencies.message_out(message, names)

    return await session.run_sync(work)


@router.post("/messages/{message_id}/regenerate", response_model=JobOut, status_code=201)
async def regenerate_message(message_id: int, body: RegenerateIn, session: AsyncSession = Depends(get_db)) -> JobOut:
    return JobOut(**await session.run_sync(lambda sync: _queue(sync, gen.create_regenerate_job(sync, message_id, body.provider, body.model))))


@router.delete("/messages/{message_id}", status_code=204)
async def delete_message(message_id: int, session: AsyncSession = Depends(get_db)) -> Response:
    def work(sync):
        message = gen.get_message(sync, message_id)
        if not gen.delete_messages(sync, [message.id]):
            raise HTTPException(status_code=409, detail="Sent messages are kept as a record and cannot be deleted")

    await session.run_sync(work)
    return Response(status_code=204)

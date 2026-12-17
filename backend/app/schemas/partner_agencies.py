from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.country_timezones import is_valid_timezone
from app.core.partner_enums import (
    CONTACT_ROLES,
    MODEL_SLOTS,
    EMAIL_STATUSES,
    PLATFORMS,
    PRIORITIES,
    SIZE_RANGES,
    SOURCES,
    STAGES,
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _blank_to_none(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def normalize_url(value: str | None) -> str | None:
    value = _blank_to_none(value)
    if value is None:
        return None
    if not re.match(r"^https?://", value, re.IGNORECASE):
        value = "https://" + value
    if " " in value or "." not in value:
        raise ValueError("Enter a valid URL")
    return value


def normalize_email(value: str | None) -> str | None:
    value = _blank_to_none(value)
    if value is None:
        return None
    if not _EMAIL_RE.match(value):
        raise ValueError("Enter a valid email address")
    return value.lower()


def _choice(value, options: tuple[str, ...], label: str):
    value = _blank_to_none(value)
    if value is not None and value not in options:
        raise ValueError(f"Unknown {label}: {value}")
    return value


class ContactIn(BaseModel):
    id: int | None = None
    full_name: str = Field(min_length=1, max_length=256)
    role: str = "Other"
    email: str | None = None
    email_status: str = "unknown"
    linkedin_url: str | None = None
    is_primary: bool = False
    do_not_contact: bool = False
    notes: str | None = None

    @field_validator("full_name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name is required")
        return value

    @field_validator("role")
    @classmethod
    def _role(cls, value: str) -> str:
        return _choice(value, CONTACT_ROLES, "role") or "Other"

    @field_validator("email_status")
    @classmethod
    def _email_status(cls, value: str) -> str:
        return _choice(value, EMAIL_STATUSES, "email status") or "unknown"

    @field_validator("email")
    @classmethod
    def _email(cls, value):
        return normalize_email(value)

    @field_validator("linkedin_url")
    @classmethod
    def _linkedin(cls, value):
        return normalize_url(value)

    @field_validator("notes")
    @classmethod
    def _notes(cls, value):
        return _blank_to_none(value)


class _AgencyFields(BaseModel):
    """Shared validation; every field optional so PATCH can reuse it."""

    name: str | None = Field(default=None, max_length=256)
    website: str | None = Field(default=None, max_length=512)
    country: str | None = None
    city: str | None = Field(default=None, max_length=128)
    timezone: str | None = None
    size_range: str | None = None
    platforms: list[str] | None = None
    services: str | None = None
    source: str | None = None
    clutch_url: str | None = Field(default=None, max_length=512)
    linkedin_company_url: str | None = Field(default=None, max_length=512)
    general_email: str | None = None
    description: str | None = None
    fit_notes: str | None = None
    priority: str | None = None
    stage: str | None = None
    email_outreach_allowed: bool | None = None
    next_action_at: datetime | None = None
    tags: list[str] | None = None
    # Keys of partnership models (checked against settings in the service) or "unknown".
    partnership_interest: list[str] | None = Field(default=None, max_length=20)
    partnership_notes: str | None = Field(default=None, max_length=10000)

    @field_validator("partnership_interest")
    @classmethod
    def _interest(cls, value):
        if value is None:
            return None
        out = [str(item).strip().lower() for item in value if str(item).strip()]
        for item in out:
            if not re.fullmatch(r"[a-z][a-z0-9_]{1,31}", item):
                raise ValueError(f"Not a partnership model key: {item[:40]}")
        return list(dict.fromkeys(out))

    @field_validator("name")
    @classmethod
    def _name(cls, value):
        value = _blank_to_none(value)
        if value is None:
            raise ValueError("Name is required")
        return value

    @field_validator("website")
    @classmethod
    def _website(cls, value):
        value = normalize_url(value)
        if value is None:
            raise ValueError("Website is required")
        return value

    @field_validator("clutch_url", "linkedin_company_url")
    @classmethod
    def _urls(cls, value):
        return normalize_url(value)

    @field_validator("general_email")
    @classmethod
    def _general_email(cls, value):
        return normalize_email(value)

    @field_validator("country")
    @classmethod
    def _country(cls, value):
        value = _blank_to_none(value)
        if value is None:
            return None
        value = value.upper()
        if not re.fullmatch(r"[A-Z]{2}", value):
            raise ValueError("Country must be a two-letter ISO code")
        return value

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value):
        value = _blank_to_none(value)
        if value is not None and not is_valid_timezone(value):
            raise ValueError(f"Unknown timezone: {value}")
        return value

    @field_validator("size_range")
    @classmethod
    def _size(cls, value):
        return _choice(value, SIZE_RANGES, "size range")

    @field_validator("source")
    @classmethod
    def _source(cls, value):
        return _choice(value, SOURCES, "source")

    @field_validator("priority")
    @classmethod
    def _priority(cls, value):
        return _choice(value, PRIORITIES, "priority")

    @field_validator("stage")
    @classmethod
    def _stage(cls, value):
        return _choice(value, STAGES, "stage")

    @field_validator("platforms")
    @classmethod
    def _platforms(cls, value):
        if value is None:
            return None
        for item in value:
            if item not in PLATFORMS:
                raise ValueError(f"Unknown platform: {item}")
        return list(dict.fromkeys(value))

    @field_validator("tags")
    @classmethod
    def _tags(cls, value):
        if value is None:
            return None
        return list(dict.fromkeys(tag.strip() for tag in value if tag and tag.strip()))

    @field_validator("city", "services", "description", "fit_notes", "partnership_notes")
    @classmethod
    def _text(cls, value):
        return _blank_to_none(value)


class AgencyCreate(_AgencyFields):
    name: str = Field(max_length=256)
    website: str = Field(max_length=512)
    contacts: list[ContactIn] = Field(default_factory=list)


class AgencyUpdate(_AgencyFields):
    # When present, the agency's contacts are synced to this list:
    # items with an id are updated, without an id created, missing ones deleted.
    contacts: list[ContactIn] | None = None


class ContactOut(BaseModel):
    id: int
    agency_id: int
    full_name: str
    role: str
    email: str | None
    email_status: str
    linkedin_url: str | None
    is_primary: bool
    do_not_contact: bool
    notes: str | None


class ContactBrief(BaseModel):
    id: int
    full_name: str
    role: str
    email: str | None
    email_status: str
    linkedin_url: str | None


class AgencyListItem(BaseModel):
    id: int
    name: str
    website: str
    country: str | None
    city: str | None
    platforms: list[str]
    stage: str
    priority: str | None
    email_outreach_allowed: bool
    last_contacted_at: datetime | None
    next_action_at: datetime | None
    tags: list[str]
    partnership_interest: list[str]
    primary_contact: ContactBrief | None
    contacts_count: int
    drafts_count: int
    sent_count: int


class AgencyPage(BaseModel):
    items: list[AgencyListItem]
    total: int
    page: int
    page_size: int


class MessageOut(BaseModel):
    id: int
    agency_id: int
    contact_id: int | None
    contact_name: str | None
    channel: str
    sequence_step: str
    variant_no: int
    subject: str | None
    body: str
    status: str
    low_personalization: bool
    personalization_note: str | None
    warnings: list[str]
    agent_provider: str | None
    agent_model: str | None
    offer_emphasis: str | None
    generation_cost_usd: float | None
    # Before the Humanize pass; None when the pass did not run.
    original_subject: str | None = None
    original_body: str | None = None
    humanize_model: str | None = None
    sender_mailbox: str | None
    # Email only: the address the message goes to; is_general when it is the agency's general inbox.
    recipient_email: str | None = None
    recipient_is_general: bool = False
    scheduled_at: datetime | None
    sent_at: datetime | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class ActivityOut(BaseModel):
    id: int
    agency_id: int
    contact_id: int | None
    contact_name: str | None
    type: str
    text: str | None
    payload: dict
    seen_at: datetime | None
    created_at: datetime


class AgencyDetail(BaseModel):
    id: int
    name: str
    website: str
    country: str | None
    city: str | None
    timezone: str | None
    size_range: str | None
    platforms: list[str]
    services: str | None
    source: str | None
    clutch_url: str | None
    linkedin_company_url: str | None
    general_email: str | None
    description: str | None
    fit_notes: str | None
    priority: str | None
    stage: str
    email_outreach_allowed: bool
    email_restricted_country: bool
    last_contacted_at: datetime | None
    next_action_at: datetime | None
    tags: list[str]
    partnership_interest: list[str]
    partnership_notes: str | None
    created_at: datetime
    updated_at: datetime
    contacts: list[ContactOut]
    messages: list[MessageOut]
    activities: list[ActivityOut]


class StageIn(BaseModel):
    stage: str
    note: str | None = None

    @field_validator("stage")
    @classmethod
    def _stage(cls, value):
        value = _choice(value, STAGES, "stage")
        if value is None:
            raise ValueError("Stage is required")
        return value


class EventIn(BaseModel):
    type: Literal["note", "call_booked", "call_done"]
    text: str | None = None
    contact_id: int | None = None


class BulkIds(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=5000)


class BulkStage(BulkIds):
    stage: str

    @field_validator("stage")
    @classmethod
    def _stage(cls, value):
        value = _choice(value, STAGES, "stage")
        if value is None:
            raise ValueError("Stage is required")
        return value


class OfferSettings(BaseModel):
    company_name: str | None = Field(default=None, max_length=128)
    sender_name: str | None = Field(default=None, max_length=128)
    platforms_stack: str | None = Field(default=None, max_length=1000)
    agencies_page_url: str | None = Field(default=None, max_length=512)
    services_summary: str | None = Field(default=None, max_length=4000)
    pricing: str | None = Field(default=None, max_length=4000)


class PartnerSettingsIn(BaseModel):
    restricted_email_countries: list[str] | None = None
    default_provider: Literal["cursor", "claude_code"] | None = None
    generation_concurrency: int | None = Field(default=None, ge=1, le=8)
    offer: OfferSettings | None = None
    # Empty string resets a text to its built-in default.
    prompt_template: str | None = Field(default=None, max_length=20000)
    general_rules: str | None = Field(default=None, max_length=10000)
    channel_rules: dict[str, str] | None = None
    opt_out_line: str | None = Field(default=None, max_length=300)
    # provider -> channel+step slot -> model; an empty value clears the slot.
    default_models: dict[str, dict[str, str]] | None = None
    partnership_models: list[dict] | None = Field(default=None, max_length=12)
    humanize_enabled: bool | None = None
    # provider -> model for the Humanize pass; empty Cursor value = the generation model.
    humanize_models: dict[str, str] | None = None
    # Empty string = the sender name from Our offer.
    signature: str | None = Field(default=None, max_length=128)
    banned_phrases: list[str] | None = Field(default=None, max_length=200)
    # Days after an email until the next follow-up: {"follow_up_1": 5, "follow_up_2": 7}.
    follow_up_intervals: dict[Literal["follow_up_1", "follow_up_2"], int] | None = None

    @field_validator("follow_up_intervals")
    @classmethod
    def _intervals(cls, value):
        if value is None:
            return None
        for step, days in value.items():
            if not 1 <= days <= 90:
                raise ValueError(f"{step}: the interval must be 1 to 90 days")
        return value

    @field_validator("banned_phrases")
    @classmethod
    def _banned(cls, value):
        if value is None:
            return None
        from app.services.partner_text import clean_phrases

        return clean_phrases(value)

    @field_validator("humanize_models")
    @classmethod
    def _humanize_models(cls, value):
        if value is None:
            return None
        from app.ai.providers.errors import AIProviderError
        from app.services.partner_generation import check_model

        out: dict[str, str] = {}
        for provider, model in value.items():
            if provider not in ("cursor", "claude_code"):
                raise ValueError(f"Unknown provider: {provider}")
            try:
                out[provider] = check_model(provider, model) or ""
            except AIProviderError as exc:
                raise ValueError(exc.message) from exc
        return out

    @field_validator("partnership_models")
    @classmethod
    def _partnership_models(cls, value):
        if value is None:
            return None
        from app.services.partner_offers import validate_models

        return validate_models(value)

    @field_validator("default_models")
    @classmethod
    def _models(cls, value):
        if value is None:
            return None
        from app.ai.providers.errors import AIProviderError
        from app.services.partner_generation import check_model

        out: dict[str, dict[str, str]] = {}
        for provider, slots in value.items():
            if provider not in ("cursor", "claude_code"):
                raise ValueError(f"Unknown provider: {provider}")
            unknown = set(slots) - set(MODEL_SLOTS)
            if unknown:
                raise ValueError(f"Unknown model slots: {', '.join(sorted(unknown))}")
            cleaned = {}
            for slot, model in slots.items():
                try:
                    checked = check_model(provider, model)
                except AIProviderError as exc:
                    raise ValueError(exc.message) from exc
                if checked:
                    cleaned[slot] = checked
            out[provider] = cleaned
        return out

    @field_validator("restricted_email_countries")
    @classmethod
    def _countries(cls, value):
        if value is None:
            return None
        out = []
        for item in value:
            code = (item or "").strip().upper()
            if not code:
                continue
            if not re.fullmatch(r"[A-Z]{2}", code):
                raise ValueError(f"Not a two-letter country code: {item}")
            out.append(code)
        return list(dict.fromkeys(out))

    @field_validator("channel_rules")
    @classmethod
    def _rules(cls, value):
        if value is None:
            return None
        allowed = {"email_initial", "email_follow_up_1", "email_follow_up_2", "linkedin_note", "linkedin_dm"}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"Unknown rule keys: {', '.join(sorted(unknown))}")
        return {key: text for key, text in value.items() if len(text) <= 10000}


class PartnerSettingsOut(BaseModel):
    restricted_email_countries: list[str]
    default_provider: str
    generation_concurrency: int
    offer: dict[str, str]
    prompt_template: str
    general_rules: str
    channel_rules: dict[str, str]
    opt_out_line: str
    default_models: dict[str, dict[str, str]]
    partnership_models: list[dict]
    humanize_enabled: bool
    humanize_models: dict[str, str]
    signature: str
    banned_phrases: list[str]
    follow_up_intervals: dict[str, int]
    defaults: dict


class PartnerMeta(BaseModel):
    stages: list[str]
    size_ranges: list[str]
    platforms: list[str]
    sources: list[str]
    priorities: list[str]
    contact_roles: list[str]
    email_statuses: list[str]
    country_timezones: dict[str, str]
    restricted_email_countries: list[str]
    # [{key, name, enabled}] in settings order, for labels and pickers.
    partnership_models: list[dict]


class ImportResult(BaseModel):
    created: int
    updated: int
    skipped: int
    errors: list[dict]


# ---------------------------------------------------------------- generation & drafts


class GeneratePreviewIn(BaseModel):
    agency_ids: list[int] = Field(min_length=1, max_length=5000)
    skip_without_description: bool = True
    contacts: Literal["primary", "all"] = "primary"


class GenerateIn(GeneratePreviewIn):
    channels: list[Literal["email", "linkedin_note", "linkedin_dm"]] = Field(min_length=1)
    steps: list[Literal["initial", "follow_up_1", "follow_up_2"]] = Field(min_length=1)
    contacts: Literal["primary", "all"] = "primary"
    variants: int = Field(default=1, ge=1, le=3)
    provider: Literal["cursor", "claude_code"] | None = None
    # Empty: per channel+step defaults from settings. Checked against the provider's allowed models.
    model: str | None = Field(default=None, max_length=128)
    # "auto", "all" or the key of an enabled partnership model.
    offer: str = Field(default="auto", max_length=32)


class RegenerateIn(BaseModel):
    provider: Literal["cursor", "claude_code"] | None = None
    model: str | None = Field(default=None, max_length=128)


class ProviderModels(BaseModel):
    provider: str
    configured: bool
    configuration_name: str | None
    configuration_model: str | None
    models: list[dict[str, str]]
    error: str | None = None


class MarkSentIn(BaseModel):
    # When it was sent; empty = now.
    sent_at: datetime | None = None
    # The mailbox the email was sent from (email only).
    from_address: str | None = Field(default=None, max_length=320)


class MessageEditIn(BaseModel):
    subject: str | None = Field(default=None, max_length=256)
    body: str | None = Field(default=None, max_length=20000)


class MessageIds(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=5000)


class DraftOut(MessageOut):
    agency_name: str
    agency_stage: str
    email_outreach_allowed: bool
    blocking: bool


class DraftPage(BaseModel):
    items: list[DraftOut]
    total: int
    page: int
    page_size: int


class JobOut(BaseModel):
    id: int
    status: str
    provider: str
    params: dict
    items: list[dict]
    total: int
    done: int
    failed: int
    skipped: int
    messages_created: int
    cost_usd: float | None
    error: str | None
    created_at: datetime | None
    finished_at: datetime | None

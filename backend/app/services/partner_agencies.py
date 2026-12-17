"""Partner agencies: CRUD, contacts, funnel stage, activity feed, list queries, CSV."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import String, Select, case, cast, delete, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.country_timezones import COUNTRY_TIMEZONES, default_timezone
from app.core.partner_enums import (
    DEFAULT_FOLLOW_UP_INTERVALS,
    CONTACT_ROLES,
    DEFAULT_RESTRICTED_EMAIL_COUNTRIES,
    EMAIL_STATUSES,
    MANUAL_EVENT_STAGES,
    PLATFORMS,
    PRIORITIES,
    SIZE_RANGES,
    SOURCES,
    STAGES,
    USER_TIMEZONE,
)
from app.models.partner_agencies import AgencyActivity, AgencyContact, OutreachMessage, PartnerAgency, PartnerSettings
from app.services.partner_offers import PARTNERSHIP_UNKNOWN, configured_models, model_keys
from app.schemas.partner_agencies import (
    ActivityOut,
    AgencyCreate,
    AgencyDetail,
    AgencyListItem,
    AgencyUpdate,
    ContactBrief,
    ContactIn,
    ContactOut,
    MessageOut,
)

# ---------------------------------------------------------------- settings

SETTINGS_DEFAULTS: dict = {
    "restricted_email_countries": list(DEFAULT_RESTRICTED_EMAIL_COUNTRIES),
    "default_provider": "cursor",
    "generation_concurrency": 2,
    # Empty values mean "use the built-in default" (see partner_prompt).
    "offer": {},
    "prompt_template": "",
    "general_rules": "",
    "channel_rules": {},
    "opt_out_line": "",
    # {"claude_code": {"email_initial": "sonnet", ...}, "cursor": {...}}; a missing slot falls back
    # to the AI Agents configuration's model.
    "default_models": {},
    # Empty list = the built-in formats (white_label, referral); see partner_offers.
    "partnership_models": [],
    # Humanize pass (partner_humanize): on by default; Claude Code uses sonnet, an empty Cursor
    # model means the generation model.
    "humanize_enabled": True,
    "humanize_models": {"claude_code": "sonnet", "cursor": ""},
    # Empty = the sender name from "offer".
    "signature": "",
    # None = the built-in list (partner_text.DEFAULT_BANNED_PHRASES).
    "banned_phrases": None,
    # Days after an email until the next follow-up: initial → follow_up_1, follow_up_1 → follow_up_2.
    "follow_up_intervals": dict(DEFAULT_FOLLOW_UP_INTERVALS),
}


def _settings_row(session: Session) -> PartnerSettings:
    row = session.scalar(select(PartnerSettings).order_by(PartnerSettings.id).limit(1))
    if row is None:
        row = PartnerSettings(config={})
        session.add(row)
        session.flush()
    return row


def get_config(session: Session) -> dict:
    row = session.scalar(select(PartnerSettings).order_by(PartnerSettings.id).limit(1))
    stored = dict(row.config or {}) if row is not None else {}
    return {**SETTINGS_DEFAULTS, **stored}


def update_config(session: Session, changes: dict, clear: tuple[str, ...] = ()) -> dict:
    """Merge changes into the stored settings; None values are ignored, keys in clear are removed."""
    row = _settings_row(session)
    merged = {**(row.config or {}), **{key: value for key, value in changes.items() if value is not None}}
    for key in clear:
        merged.pop(key, None)
    row.config = merged  # reassign so the JSON column is marked dirty
    session.flush()
    return get_config(session)


def restricted_countries(session: Session) -> set[str]:
    return {code.upper() for code in get_config(session)["restricted_email_countries"]}


def default_email_allowed(country: str | None, restricted: set[str]) -> bool:
    return not (country and country.upper() in restricted)


# ---------------------------------------------------------------- helpers


def domain_of(url: str) -> str:
    parsed = urlparse(url if "://" in url else f"https://{url}")
    host = (parsed.hostname or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host:
        raise HTTPException(status_code=422, detail="Website must contain a domain name")
    return host


def _now() -> datetime:
    return datetime.now(timezone.utc)


def end_of_user_today(now: datetime | None = None) -> datetime:
    """End of the current calendar day in the user's timezone, as UTC."""
    tz = ZoneInfo(USER_TIMEZONE)
    local = (now or _now()).astimezone(tz)
    end_local = datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=tz)
    return end_local.astimezone(timezone.utc)


def get_agency(session: Session, agency_id: int) -> PartnerAgency:
    row = session.get(PartnerAgency, agency_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Agency not found")
    return row


def _ensure_unique_domain(session: Session, domain: str, agency_id: int | None = None) -> None:
    stmt = select(PartnerAgency).where(PartnerAgency.domain == domain)
    if agency_id is not None:
        stmt = stmt.where(PartnerAgency.id != agency_id)
    other = session.scalar(stmt)
    if other is not None:
        raise HTTPException(status_code=409, detail=f"An agency with this website already exists: {other.name}")


def add_activity(
    session: Session,
    agency: PartnerAgency,
    type_: str,
    text: str | None = None,
    *,
    contact_id: int | None = None,
    payload: dict | None = None,
) -> AgencyActivity:
    row = AgencyActivity(agency_id=agency.id, contact_id=contact_id, type=type_, text=text, payload=payload or {})
    session.add(row)
    session.flush()
    return row


def change_stage(
    session: Session,
    agency: PartnerAgency,
    stage: str,
    *,
    source: str = "manual",
    note: str | None = None,
    contact_id: int | None = None,
) -> bool:
    """Move the agency to a stage and log it. Returns False when it was already there."""
    if stage not in STAGES:
        raise HTTPException(status_code=422, detail=f"Unknown stage: {stage}")
    previous = agency.stage
    if previous == stage:
        return False
    agency.stage = stage
    add_activity(
        session,
        agency,
        "stage_change",
        note,
        contact_id=contact_id,
        payload={"from": previous, "to": stage, "source": source},
    )
    return True


# ---------------------------------------------------------------- contacts


def _sync_contacts(session: Session, agency: PartnerAgency, contacts: list[ContactIn]) -> None:
    primaries = [item for item in contacts if item.is_primary]
    if len(primaries) > 1:
        raise HTTPException(status_code=422, detail="Only one contact can be primary")
    existing = {row.id: row for row in agency.contacts}
    keep: set[int] = set()
    for item in contacts:
        if item.id is not None and item.id not in existing:
            raise HTTPException(status_code=422, detail=f"Contact {item.id} does not belong to this agency")
        if item.id is not None:
            keep.add(item.id)
    for contact_id, row in existing.items():
        if contact_id not in keep:
            agency.contacts.remove(row)
    # Clear primary flags first so the partial unique index never sees two.
    for row in agency.contacts:
        row.is_primary = False
    session.flush()

    rows: list[AgencyContact] = []
    for item in contacts:
        data = item.model_dump(exclude={"id", "is_primary"})
        if item.id is not None:
            row = existing[item.id]
            for key, value in data.items():
                setattr(row, key, value)
        else:
            row = AgencyContact(**data)
            agency.contacts.append(row)
        rows.append(row)
    session.flush()
    primary_index = next((index for index, item in enumerate(contacts) if item.is_primary), 0 if rows else None)
    if primary_index is not None:
        rows[primary_index].is_primary = True
        session.flush()


def add_contact(session: Session, agency: PartnerAgency, item: ContactIn) -> AgencyContact:
    if item.is_primary:
        for row in agency.contacts:
            row.is_primary = False
        session.flush()
    row = AgencyContact(**item.model_dump(exclude={"id"}))
    if not agency.contacts:
        row.is_primary = True
    agency.contacts.append(row)
    session.flush()
    return row


def get_contact(session: Session, contact_id: int) -> AgencyContact:
    row = session.get(AgencyContact, contact_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return row


def update_contact(session: Session, contact: AgencyContact, item: ContactIn) -> AgencyContact:
    if item.is_primary and not contact.is_primary:
        for row in contact.agency.contacts:
            row.is_primary = False
        session.flush()
    for key, value in item.model_dump(exclude={"id"}).items():
        setattr(contact, key, value)
    session.flush()
    return contact


def delete_contact(session: Session, contact: AgencyContact) -> None:
    agency = contact.agency
    was_primary = contact.is_primary
    agency.contacts.remove(contact)
    session.flush()
    if was_primary and agency.contacts:
        agency.contacts[0].is_primary = True
        session.flush()


# ---------------------------------------------------------------- agencies


def create_agency(session: Session, payload: AgencyCreate) -> PartnerAgency:
    domain = domain_of(payload.website)
    _ensure_unique_domain(session, domain)
    data = payload.model_dump(exclude={"contacts"})
    if data.get("email_outreach_allowed") is None:
        data["email_outreach_allowed"] = default_email_allowed(data.get("country"), restricted_countries(session))
    if not data.get("timezone"):
        data["timezone"] = default_timezone(data.get("country"))
    data["platforms"] = data.get("platforms") or []
    data["tags"] = data.get("tags") or []
    data["stage"] = data.get("stage") or "new"
    data["partnership_interest"] = _check_interest(session, data.get("partnership_interest") or [], [])
    agency = PartnerAgency(domain=domain, **data)
    session.add(agency)
    session.flush()
    if agency.partnership_interest:
        _log_interest(session, agency, [], agency.partnership_interest)
    if payload.contacts:
        _sync_contacts(session, agency, payload.contacts)
    if agency.stage != "new":
        add_activity(session, agency, "stage_change", None, payload={"from": None, "to": agency.stage, "source": "manual"})
    return agency


def update_agency(session: Session, agency: PartnerAgency, payload: AgencyUpdate) -> PartnerAgency:
    data = payload.model_dump(exclude_unset=True, exclude={"contacts"})
    for required in ("name", "website"):
        if required in data and data[required] is None:
            raise HTTPException(status_code=422, detail=f"{required.capitalize()} is required")
    if "website" in data:
        domain = domain_of(data["website"])
        _ensure_unique_domain(session, domain, agency.id)
        agency.domain = domain
    country_changed = "country" in data and data["country"] != agency.country
    if country_changed and "email_outreach_allowed" not in data:
        data["email_outreach_allowed"] = default_email_allowed(data["country"], restricted_countries(session))
    if country_changed and "timezone" not in data:
        data["timezone"] = default_timezone(data["country"]) or agency.timezone
    if data.get("email_outreach_allowed") is None:
        data.pop("email_outreach_allowed", None)
    stage = data.pop("stage", None)
    for key in ("platforms", "tags", "partnership_interest"):
        if key in data and data[key] is None:
            data[key] = []
    if "partnership_interest" in data:
        before = list(agency.partnership_interest or [])
        data["partnership_interest"] = _check_interest(session, data["partnership_interest"], before)
        if set(data["partnership_interest"]) != set(before):
            _log_interest(session, agency, before, data["partnership_interest"])
    for key, value in data.items():
        setattr(agency, key, value)
    if stage is not None:
        change_stage(session, agency, stage)
    if payload.contacts is not None:
        _sync_contacts(session, agency, payload.contacts)
    session.flush()
    return agency


def _check_interest(session: Session, values: list[str], current: list[str]) -> list[str]:
    """Known partnership model keys or "unknown"; keys the agency already has stay valid
    even if the model was later removed from settings."""
    allowed = set(model_keys(get_config(session))) | {PARTNERSHIP_UNKNOWN} | set(current)
    unknown = [value for value in values if value not in allowed]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown partnership model: {', '.join(unknown)}")
    if len(values) > 1 and PARTNERSHIP_UNKNOWN in values:
        values = [value for value in values if value != PARTNERSHIP_UNKNOWN]  # a real answer replaces "unknown"
    return list(dict.fromkeys(values))


def _log_interest(session: Session, agency: PartnerAgency, before: list[str], after: list[str]) -> None:
    names = {item["key"]: item["name"] for item in configured_models(get_config(session))}
    label = lambda keys: ", ".join(names.get(key, key) for key in keys) or "none"  # noqa: E731
    add_activity(
        session,
        agency,
        "partnership_change",
        f"Partnership interest: {label(before)} → {label(after)}",
        payload={"from": before, "to": after},
    )


def delete_agencies(session: Session, ids: list[int]) -> int:
    """Hard delete; contacts, messages and activity go with the agency (privacy)."""
    ids = list(dict.fromkeys(ids))
    session.execute(delete(AgencyActivity).where(AgencyActivity.agency_id.in_(ids)))
    session.execute(delete(OutreachMessage).where(OutreachMessage.agency_id.in_(ids)))
    session.execute(delete(AgencyContact).where(AgencyContact.agency_id.in_(ids)))
    result = session.execute(delete(PartnerAgency).where(PartnerAgency.id.in_(ids)))
    session.expire_all()
    return int(result.rowcount or 0)


def bulk_change_stage(session: Session, ids: list[int], stage: str) -> int:
    changed = 0
    for agency in session.scalars(select(PartnerAgency).where(PartnerAgency.id.in_(ids))).all():
        if change_stage(session, agency, stage):
            changed += 1
    return changed


def log_event(session: Session, agency: PartnerAgency, type_: str, text: str | None, contact_id: int | None) -> AgencyActivity:
    if type_ not in MANUAL_EVENT_STAGES:
        raise HTTPException(status_code=422, detail=f"Unsupported event: {type_}")
    if type_ == "note" and not (text or "").strip():
        raise HTTPException(status_code=422, detail="Note text is required")
    if contact_id is not None:
        contact = session.get(AgencyContact, contact_id)
        if contact is None or contact.agency_id != agency.id:
            raise HTTPException(status_code=422, detail="Contact does not belong to this agency")
    row = add_activity(session, agency, type_, (text or "").strip() or None, contact_id=contact_id)
    stage = MANUAL_EVENT_STAGES[type_]
    if stage:
        change_stage(session, agency, stage, source=type_, contact_id=contact_id)
    return row


# ---------------------------------------------------------------- listing

SORTS = {"name", "country", "stage", "priority", "last_contacted_at", "next_action_at", "created_at"}


@dataclass
class AgencyFilters:
    q: str | None = None
    stage: list[str] | None = None
    country: list[str] | None = None
    platform: str | None = None
    partnership: str | None = None  # a model key, "unknown", or "none" for not set
    priority: str | None = None
    action_due: bool = False
    email_blocked: bool = False
    ids: list[int] | None = None
    sort: str = "created_at"
    direction: str = "desc"


def agency_query(filters: AgencyFilters, now: datetime | None = None) -> Select:
    stmt = select(PartnerAgency)
    if filters.ids:
        stmt = stmt.where(PartnerAgency.id.in_(filters.ids))
    if filters.q:
        like = f"%{filters.q.strip()}%"
        contact_match = exists(
            select(1).where(
                AgencyContact.agency_id == PartnerAgency.id,
                or_(AgencyContact.full_name.ilike(like), AgencyContact.email.ilike(like)),
            )
        )
        stmt = stmt.where(
            or_(PartnerAgency.name.ilike(like), PartnerAgency.website.ilike(like), PartnerAgency.general_email.ilike(like), contact_match)
        )
    if filters.stage:
        stmt = stmt.where(PartnerAgency.stage.in_(filters.stage))
    if filters.country:
        stmt = stmt.where(PartnerAgency.country.in_([code.upper() for code in filters.country]))
    if filters.platform:
        # JSON list stored as text: match the quoted value.
        stmt = stmt.where(cast(PartnerAgency.platforms, String).like(f'%"{filters.platform}"%'))
    if filters.partnership == "none":
        stmt = stmt.where(or_(PartnerAgency.partnership_interest.is_(None), cast(PartnerAgency.partnership_interest, String) == "[]"))
    elif filters.partnership:
        stmt = stmt.where(cast(PartnerAgency.partnership_interest, String).like(f'%"{filters.partnership}"%'))
    if filters.priority:
        stmt = stmt.where(PartnerAgency.priority == filters.priority)
    if filters.action_due:
        stmt = stmt.where(PartnerAgency.next_action_at.is_not(None), PartnerAgency.next_action_at < end_of_user_today(now))
    if filters.email_blocked:
        stmt = stmt.where(PartnerAgency.email_outreach_allowed.is_(False))

    direction = "asc" if filters.direction == "asc" else "desc"
    sort = filters.sort if filters.sort in SORTS else "created_at"
    if sort == "stage":
        column = case({value: index for index, value in enumerate(STAGES)}, value=PartnerAgency.stage)
    else:
        column = getattr(PartnerAgency, sort)
    if sort in {"last_contacted_at", "next_action_at", "priority", "country"}:
        ordered = column.asc().nulls_last() if direction == "asc" else column.desc().nulls_last()
    else:
        ordered = column.asc() if direction == "asc" else column.desc()
    return stmt.order_by(ordered, PartnerAgency.id.desc())


def _contact_brief(contact: AgencyContact | None) -> ContactBrief | None:
    if contact is None:
        return None
    return ContactBrief(
        id=contact.id,
        full_name=contact.full_name,
        role=contact.role,
        email=contact.email,
        email_status=contact.email_status,
        linkedin_url=contact.linkedin_url,
    )


def list_items(session: Session, agencies: list[PartnerAgency]) -> list[AgencyListItem]:
    ids = [agency.id for agency in agencies]
    if not ids:
        return []
    contacts: dict[int, list[AgencyContact]] = {}
    for contact in session.scalars(select(AgencyContact).where(AgencyContact.agency_id.in_(ids)).order_by(AgencyContact.id)):
        contacts.setdefault(contact.agency_id, []).append(contact)
    counts: dict[tuple[int, str], int] = {}
    for agency_id, status, count in session.execute(
        select(OutreachMessage.agency_id, OutreachMessage.status, func.count())
        .where(OutreachMessage.agency_id.in_(ids), OutreachMessage.status.in_(("draft", "sent")))
        .group_by(OutreachMessage.agency_id, OutreachMessage.status)
    ):
        counts[(agency_id, status)] = int(count)
    items = []
    for agency in agencies:
        rows = contacts.get(agency.id, [])
        primary = next((row for row in rows if row.is_primary), rows[0] if rows else None)
        items.append(
            AgencyListItem(
                id=agency.id,
                name=agency.name,
                website=agency.website,
                country=agency.country,
                city=agency.city,
                platforms=list(agency.platforms or []),
                stage=agency.stage,
                priority=agency.priority,
                email_outreach_allowed=agency.email_outreach_allowed,
                last_contacted_at=agency.last_contacted_at,
                next_action_at=agency.next_action_at,
                tags=list(agency.tags or []),
                partnership_interest=list(agency.partnership_interest or []),
                primary_contact=_contact_brief(primary),
                contacts_count=len(rows),
                drafts_count=counts.get((agency.id, "draft"), 0),
                sent_count=counts.get((agency.id, "sent"), 0),
            )
        )
    return items


def list_page(session: Session, filters: AgencyFilters, page: int, page_size: int) -> tuple[list[AgencyListItem], int]:
    stmt = agency_query(filters)
    total = int(session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)
    rows = session.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return list_items(session, list(rows)), total


def contact_out(contact: AgencyContact) -> ContactOut:
    return ContactOut(
        id=contact.id,
        agency_id=contact.agency_id,
        full_name=contact.full_name,
        role=contact.role,
        email=contact.email,
        email_status=contact.email_status,
        linkedin_url=contact.linkedin_url,
        is_primary=contact.is_primary,
        do_not_contact=contact.do_not_contact,
        notes=contact.notes,
    )


def email_recipient(agency: PartnerAgency | None, contact: AgencyContact | None) -> tuple[str | None, bool]:
    """Where an email to this contact goes: (address, is_general_inbox).

    The contact's own address wins; without one the email goes to the agency's general
    address (still greeting the contact by name). (None, False) means there is no address.
    """
    if contact is not None and contact.email:
        return contact.email, False
    general = agency.general_email if agency is not None else None
    return (general, True) if general else (None, False)


def message_out(message: OutreachMessage, names: dict[int, str]) -> MessageOut:
    recipient, is_general = (
        email_recipient(message.agency, message.contact) if message.channel == "email" else (None, False)
    )
    return MessageOut(
        id=message.id,
        agency_id=message.agency_id,
        contact_id=message.contact_id,
        contact_name=names.get(message.contact_id) if message.contact_id else None,
        channel=message.channel,
        sequence_step=message.sequence_step,
        variant_no=message.variant_no,
        subject=message.subject,
        body=message.body,
        status=message.status,
        low_personalization=message.low_personalization,
        personalization_note=message.personalization_note,
        warnings=list(message.warnings or []),
        agent_provider=message.agent_provider,
        agent_model=message.agent_model,
        offer_emphasis=message.offer_emphasis,
        generation_cost_usd=float(message.generation_cost_usd) if message.generation_cost_usd is not None else None,
        original_subject=message.original_subject,
        original_body=message.original_body,
        humanize_model=message.humanize_model,
        sender_mailbox=message.sender_mailbox,
        recipient_email=recipient,
        recipient_is_general=is_general,
        scheduled_at=message.scheduled_at,
        sent_at=message.sent_at,
        error=message.error,
        created_at=message.created_at,
        updated_at=message.updated_at,
    )


def activity_out(activity: AgencyActivity, names: dict[int, str]) -> ActivityOut:
    return ActivityOut(
        id=activity.id,
        agency_id=activity.agency_id,
        contact_id=activity.contact_id,
        contact_name=names.get(activity.contact_id) if activity.contact_id else None,
        type=activity.type,
        text=activity.text,
        payload=dict(activity.payload or {}),
        seen_at=activity.seen_at,
        created_at=activity.created_at,
    )


def detail(session: Session, agency_id: int) -> AgencyDetail:
    session.expire_all()
    agency = session.scalar(
        select(PartnerAgency).where(PartnerAgency.id == agency_id).options(selectinload(PartnerAgency.contacts))
    )
    if agency is None:
        raise HTTPException(status_code=404, detail="Agency not found")
    names = {contact.id: contact.full_name for contact in agency.contacts}
    messages = session.scalars(
        select(OutreachMessage)
        .where(OutreachMessage.agency_id == agency.id)
        .order_by(OutreachMessage.channel, OutreachMessage.sequence_step, OutreachMessage.variant_no, OutreachMessage.id)
    ).all()
    activities = session.scalars(
        select(AgencyActivity)
        .where(AgencyActivity.agency_id == agency.id)
        .order_by(AgencyActivity.created_at.desc(), AgencyActivity.id.desc())
        .limit(500)
    ).all()
    restricted = restricted_countries(session)
    return AgencyDetail(
        id=agency.id,
        name=agency.name,
        website=agency.website,
        country=agency.country,
        city=agency.city,
        timezone=agency.timezone,
        size_range=agency.size_range,
        platforms=list(agency.platforms or []),
        services=agency.services,
        source=agency.source,
        clutch_url=agency.clutch_url,
        linkedin_company_url=agency.linkedin_company_url,
        general_email=agency.general_email,
        description=agency.description,
        fit_notes=agency.fit_notes,
        priority=agency.priority,
        stage=agency.stage,
        email_outreach_allowed=agency.email_outreach_allowed,
        email_restricted_country=bool(agency.country and agency.country in restricted),
        last_contacted_at=agency.last_contacted_at,
        next_action_at=agency.next_action_at,
        tags=list(agency.tags or []),
        partnership_interest=list(agency.partnership_interest or []),
        partnership_notes=agency.partnership_notes,
        created_at=agency.created_at,
        updated_at=agency.updated_at,
        contacts=[contact_out(contact) for contact in agency.contacts],
        messages=[message_out(message, names) for message in messages],
        activities=[activity_out(activity, names) for activity in activities],
    )


def meta(session: Session) -> dict:
    return {
        "stages": list(STAGES),
        "size_ranges": list(SIZE_RANGES),
        "platforms": list(PLATFORMS),
        "sources": list(SOURCES),
        "priorities": list(PRIORITIES),
        "contact_roles": list(CONTACT_ROLES),
        "email_statuses": list(EMAIL_STATUSES),
        "country_timezones": dict(COUNTRY_TIMEZONES),
        "restricted_email_countries": sorted(restricted_countries(session)),
        "partnership_models": [
            {"key": item["key"], "name": item["name"], "enabled": bool(item.get("enabled"))}
            for item in configured_models(get_config(session))
        ],
    }


# ---------------------------------------------------------------- CSV

CSV_COLUMNS = [
    "name",
    "website",
    "country",
    "city",
    "timezone",
    "size_range",
    "platforms",
    "services",
    "source",
    "clutch_url",
    "linkedin_company_url",
    "general_email",
    "priority",
    "stage",
    "email_outreach_allowed",
    "fit_notes",
    "description",
    "tags",
    "partnership_interest",
    "partnership_notes",
    "last_contacted_at",
    "next_action_at",
    "contact_name",
    "contact_role",
    "contact_email",
    "contact_email_status",
    "contact_linkedin_url",
]


def _csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def export_csv(session: Session, filters: AgencyFilters) -> str:
    agencies = session.scalars(agency_query(filters).options(selectinload(PartnerAgency.contacts))).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for agency in agencies:
        base = [
            agency.name,
            agency.website,
            agency.country,
            agency.city,
            agency.timezone,
            agency.size_range,
            ";".join(agency.platforms or []),
            agency.services,
            agency.source,
            agency.clutch_url,
            agency.linkedin_company_url,
            agency.general_email,
            agency.priority,
            agency.stage,
            "true" if agency.email_outreach_allowed else "false",
            agency.fit_notes,
            agency.description,
            ";".join(agency.tags or []),
            ";".join(agency.partnership_interest or []),
            agency.partnership_notes,
            agency.last_contacted_at.isoformat() if agency.last_contacted_at else "",
            agency.next_action_at.isoformat() if agency.next_action_at else "",
        ]
        contacts = sorted(agency.contacts, key=lambda row: (not row.is_primary, row.id)) or [None]
        for contact in contacts:
            extra = (
                [contact.full_name, contact.role, contact.email, contact.email_status, contact.linkedin_url]
                if contact
                else ["", "", "", "", ""]
            )
            writer.writerow([_csv_safe(value) for value in base + extra])
    return buffer.getvalue()


def _split(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").replace(",", ";").split(";") if item.strip()]


def _bool(value: str | None) -> bool | None:
    value = (value or "").strip().lower()
    if value in {"true", "yes", "1", "y"}:
        return True
    if value in {"false", "no", "0", "n"}:
        return False
    return None


def import_csv(session: Session, raw: bytes) -> dict:
    """Create agencies by website; extra rows for the same website add contacts."""
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    created = updated = skipped = 0
    errors: list[dict] = []
    interest_keys = set(model_keys(get_config(session))) | {PARTNERSHIP_UNKNOWN}
    for index, row in enumerate(reader, start=2):
        row = {(key or "").strip().lower(): (value or "").strip() for key, value in row.items()}
        try:
            with session.begin_nested():
                website = row.get("website") or ""
                if not website:
                    raise ValueError("website is required")
                platforms = _split(row.get("platforms"))
                known = {item.lower(): item for item in PLATFORMS}
                platforms = [known.get(item.lower(), "Other") for item in platforms]
                contact = None
                if row.get("contact_name"):
                    contact = ContactIn(
                        full_name=row["contact_name"],
                        role=row.get("contact_role") if row.get("contact_role") in CONTACT_ROLES else "Other",
                        email=row.get("contact_email") or None,
                        email_status=row.get("contact_email_status") or "unknown",
                        linkedin_url=row.get("contact_linkedin_url") or None,
                    )
                domain = domain_of(website)
                agency = session.scalar(select(PartnerAgency).where(PartnerAgency.domain == domain))
                if agency is None:
                    payload = AgencyCreate(
                        name=row.get("name") or domain,
                        website=website,
                        country=row.get("country") or None,
                        city=row.get("city") or None,
                        timezone=row.get("timezone") or None,
                        size_range=row.get("size_range") or None,
                        platforms=list(dict.fromkeys(platforms)),
                        services=row.get("services") or None,
                        source=row.get("source") or None,
                        clutch_url=row.get("clutch_url") or None,
                        linkedin_company_url=row.get("linkedin_company_url") or None,
                        general_email=row.get("general_email") or None,
                        priority=(row.get("priority") or "").upper() or None,
                        stage=row.get("stage") or None,
                        email_outreach_allowed=_bool(row.get("email_outreach_allowed")),
                        fit_notes=row.get("fit_notes") or None,
                        description=row.get("description") or None,
                        tags=_split(row.get("tags")),
                        partnership_interest=[
                            key for key in _split(row.get("partnership_interest")) if key in interest_keys
                        ],
                        partnership_notes=row.get("partnership_notes") or None,
                        contacts=[contact] if contact else [],
                    )
                    create_agency(session, payload)
                    created += 1
                elif contact is not None:
                    duplicate = any(
                        (contact.email and existing.email == contact.email)
                        or existing.full_name.casefold() == contact.full_name.casefold()
                        for existing in agency.contacts
                    )
                    if duplicate:
                        skipped += 1
                    else:
                        add_contact(session, agency, contact)
                        updated += 1
                else:
                    skipped += 1
        except HTTPException as exc:
            errors.append({"row": index, "message": str(exc.detail)})
        except ValueError as exc:
            message = str(exc).splitlines()
            errors.append({"row": index, "message": "; ".join(line for line in message if line.strip())[:300]})
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors}

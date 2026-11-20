"""LinkedIn outreach membership, selection, and per-person message generation."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import HTTPException
from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.crm_foundation import CrmCompany, CrmCompanyPerson, CrmCompanyProject, CrmPerson, CrmProject, CrmProjectPerson
from app.models.crm_outreach import (
    OUTREACH_STATUSES,
    CrmOutreachCompany,
    CrmOutreachJob,
    CrmOutreachMember,
    CrmOutreachMessage,
    CrmOutreachStatusEvent,
)
from app.models.crm_tags import CrmPersonTag

FOLLOWUP_BLOCKED = {"do_not_contact", "not_interested", "replied"}
CompleteFn = Callable[[str, str], str]


def linkedin_verified(url: str | None) -> bool:
    if not url:
        return False
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    return parsed.scheme in {"http", "https"} and host.endswith("linkedin.com") and "/in/" in parsed.path


def _company(session: Session, outreach_id: int) -> CrmOutreachCompany:
    row = session.get(CrmOutreachCompany, outreach_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Outreach company not found")
    return row


def create_company(session: Session, payload) -> CrmOutreachCompany:
    row = CrmOutreachCompany(
        name=payload.name.strip(),
        description=payload.description,
        outreach_instructions=payload.outreach_instructions,
        followup_instructions=payload.followup_instructions,
        followup_enabled=payload.followup_enabled,
        followup_stages=payload.followup_stages,
        followup_days_json=json.dumps(payload.followup_days),
        mark_open_as_reached=payload.mark_open_as_reached,
    )
    session.add(row)
    session.flush()
    return row


def update_company(session: Session, outreach_id: int, payload) -> CrmOutreachCompany:
    row = _company(session, outreach_id)
    data = payload.model_dump(exclude_unset=True)
    if "followup_days" in data:
        row.followup_days_json = json.dumps(data.pop("followup_days"))
    for key, value in data.items():
        setattr(row, key, value)
    session.flush()
    return row


def add_people(session: Session, outreach_id: int, person_ids: list[int]) -> int:
    _company(session, outreach_id)
    added = 0
    for person_id in dict.fromkeys(person_ids):
        if session.get(CrmPerson, person_id) is None:
            raise HTTPException(status_code=422, detail=f"Person {person_id} was not found")
        exists_row = session.scalar(
            select(CrmOutreachMember.id).where(
                CrmOutreachMember.outreach_company_id == outreach_id,
                CrmOutreachMember.person_id == person_id,
            )
        )
        if exists_row:
            continue
        session.add(CrmOutreachMember(outreach_company_id=outreach_id, person_id=person_id, status="not_contacted"))
        added += 1
    session.flush()
    return added


def remove_people(session: Session, outreach_id: int, person_ids: list[int]) -> int:
    rows = session.scalars(
        select(CrmOutreachMember).where(
            CrmOutreachMember.outreach_company_id == outreach_id,
            CrmOutreachMember.person_id.in_(person_ids),
        )
    ).all()
    for row in rows:
        session.delete(row)
    session.flush()
    return len(rows)


def member_query(outreach_id: int, filters) -> Select:
    stmt = select(CrmOutreachMember).join(CrmPerson).where(CrmOutreachMember.outreach_company_id == outreach_id)
    linkedin = getattr(filters, "linkedin", "verified") or "verified"
    if linkedin == "verified":
        stmt = stmt.where(CrmPerson.linkedin_url.ilike("%linkedin.com/in/%"))
    elif linkedin == "unverified":
        stmt = stmt.where(or_(CrmPerson.linkedin_url.is_(None), ~CrmPerson.linkedin_url.ilike("%linkedin.com/in/%")))
    if filters.job_title:
        stmt = stmt.where(CrmPerson.job_title.ilike(f"%{filters.job_title}%"))
    if filters.country:
        stmt = stmt.where(func.lower(CrmPerson.country) == filters.country.casefold())
    if getattr(filters, "company", None):
        stmt = stmt.where(
            exists(
                select(1)
                .select_from(CrmCompanyPerson)
                .join(CrmCompany, CrmCompany.id == CrmCompanyPerson.company_id)
                .where(CrmCompanyPerson.person_id == CrmPerson.id, CrmCompany.name.ilike(f"%{filters.company}%"))
            )
        )
    if filters.company_id:
        stmt = stmt.where(
            exists(
                select(1).where(
                    CrmCompanyPerson.person_id == CrmPerson.id,
                    CrmCompanyPerson.company_id == filters.company_id,
                )
            )
        )
    if filters.industry_id:
        stmt = stmt.where(
            exists(
                select(1)
                .select_from(CrmCompanyPerson)
                .join(CrmCompany, CrmCompany.id == CrmCompanyPerson.company_id)
                .where(CrmCompanyPerson.person_id == CrmPerson.id, CrmCompany.industry_id == filters.industry_id)
            )
        )
    if filters.tag_ids:
        stmt = stmt.where(
            exists(select(1).where(CrmPersonTag.person_id == CrmPerson.id, CrmPersonTag.tag_id.in_(filters.tag_ids)))
        )
    if filters.status:
        if filters.status not in OUTREACH_STATUSES:
            raise HTTPException(status_code=422, detail="Unknown outreach status")
        stmt = stmt.where(CrmOutreachMember.status == filters.status)
    if filters.contacted == "contacted":
        stmt = stmt.where(CrmOutreachMember.status != "not_contacted")
    elif filters.contacted == "not_contacted":
        stmt = stmt.where(CrmOutreachMember.status == "not_contacted")
    current_message = exists(
        select(1).where(
            CrmOutreachMessage.member_id == CrmOutreachMember.id,
            CrmOutreachMessage.is_current.is_(True),
            CrmOutreachMessage.kind == "outreach",
        )
    )
    if filters.generated == "generated":
        stmt = stmt.where(current_message)
    elif filters.generated == "missing":
        stmt = stmt.where(~current_message)
    if getattr(filters, "q", None):
        stmt = stmt.where(CrmPerson.full_name.ilike(f"%{filters.q}%"))
    return stmt.order_by(CrmPerson.full_name, CrmOutreachMember.id)


def resolve_members(session: Session, outreach_id: int, selection) -> list[CrmOutreachMember]:
    stmt = member_query(outreach_id, selection).options(selectinload(CrmOutreachMember.person))
    if selection.mode == "ids":
        if not selection.person_ids:
            return []
        stmt = stmt.where(CrmOutreachMember.person_id.in_(selection.person_ids))
    elif selection.mode == "page":
        stmt = stmt.offset((selection.page - 1) * selection.page_size).limit(selection.page_size)
    rows = list(session.scalars(stmt).unique().all())
    if selection.mode == "matching" and selection.excluded_ids:
        blocked = set(selection.excluded_ids)
        rows = [row for row in rows if row.person_id not in blocked]
    return rows


def selection_summary(session: Session, outreach_id: int, selection) -> dict:
    rows = resolve_members(session, outreach_id, selection)
    eligible = [row for row in rows if _eligible(row, selection.include_unverified, selection.kind)]
    return {"selected": len(rows), "eligible": len(eligible), "skipped": len(rows) - len(eligible)}


def _eligible(member: CrmOutreachMember, include_unverified: bool, kind: str) -> bool:
    if member.status == "do_not_contact":
        return False
    if kind == "followup" and member.status in FOLLOWUP_BLOCKED:
        return False
    if not include_unverified and not linkedin_verified(member.person.linkedin_url):
        return False
    return True


def create_job(session: Session, outreach_id: int, selection, *, inline: bool = False) -> CrmOutreachJob:
    _company(session, outreach_id)
    rows = resolve_members(session, outreach_id, selection)
    if selection.kind == "followup":
        company = _company(session, outreach_id)
        rows = [row for row in rows if followup_due(session, company, row)]
    items = []
    skipped = 0
    for member in rows:
        if not _eligible(member, selection.include_unverified, selection.kind):
            skipped += 1
            continue
        current = _current_message(session, member.id, selection.kind, _stage_for(member, selection.kind))
        if current and not selection.regenerate:
            skipped += 1
            continue
        items.append({"person_id": member.person_id, "member_id": member.id, "status": "pending", "error": None})
    job = CrmOutreachJob(
        outreach_company_id=outreach_id,
        kind=selection.kind,
        status="pending",
        regenerate=selection.regenerate,
        include_unverified=selection.include_unverified,
        selection_json=selection.model_dump_json(),
        items_json=json.dumps(items),
        total=len(items),
        pending_count=len(items),
        skipped_count=skipped,
    )
    session.add(job)
    session.flush()
    if inline:
        execute_job(session, job.id)
    return job


def _stage_for(member: CrmOutreachMember, kind: str) -> int:
    if kind != "followup":
        return 0
    if member.status == "followup_1_sent":
        return 2
    return 1


def _current_message(session: Session, member_id: int, kind: str, stage: int) -> CrmOutreachMessage | None:
    return session.scalar(
        select(CrmOutreachMessage).where(
            CrmOutreachMessage.member_id == member_id,
            CrmOutreachMessage.kind == kind,
            CrmOutreachMessage.stage == stage,
            CrmOutreachMessage.is_current.is_(True),
        )
    )


def person_prompt(session: Session, company: CrmOutreachCompany, person: CrmPerson, kind: str) -> tuple[str, str]:
    employers = []
    for link in session.scalars(
        select(CrmCompanyPerson).where(CrmCompanyPerson.person_id == person.id).options(selectinload(CrmCompanyPerson.company))
    ).all():
        company_row = link.company
        employers.append(
            {
                "name": company_row.name,
                "title": link.job_title or person.job_title,
                "current": link.is_current,
                "relationship": link.relationship_type,
                "description": (company_row.description or company_row.business_activity or "")[:800],
            }
        )
    projects = []
    for link in session.scalars(
        select(CrmProjectPerson).where(CrmProjectPerson.person_id == person.id).options(selectinload(CrmProjectPerson.project))
    ).all():
        projects.append({"name": link.project.name, "role": link.role, "description": (link.project.description or "")[:500]})
    for company_link in session.scalars(select(CrmCompanyPerson).where(CrmCompanyPerson.person_id == person.id, CrmCompanyPerson.is_current.is_(True))).all():
        for project_link in session.scalars(
            select(CrmCompanyProject).where(CrmCompanyProject.company_id == company_link.company_id).options(selectinload(CrmCompanyProject.project))
        ).all():
            projects.append({"name": project_link.project.name, "role": "company project", "description": (project_link.project.description or "")[:500]})
    history = [
        {"kind": message.kind, "stage": message.stage, "body": message.body, "version": message.version}
        for message in session.scalars(
            select(CrmOutreachMessage)
            .join(CrmOutreachMember)
            .where(CrmOutreachMember.person_id == person.id, CrmOutreachMember.outreach_company_id == company.id)
            .order_by(CrmOutreachMessage.id)
        ).all()
    ]
    system = (
        "Write one short LinkedIn message for this one person. "
        "Use only the supplied facts. Do not invent employers, projects, or mutual connections. "
        "Sound like a person, not a template. Return only the message text.\n\n"
        f"Outreach description:\n{company.description or ''}\n\n"
        f"Outreach instructions:\n{company.outreach_instructions or ''}\n\n"
        f"Follow-up instructions:\n{company.followup_instructions or ''}"
    )
    user = json.dumps(
        {
            "kind": kind,
            "person": {
                "name": person.full_name,
                "title": person.job_title,
                "description": person.description,
                "responsibilities": person.responsibilities,
                "country": person.country,
            },
            "employers": employers[:5],
            "projects": projects[:8],
            "previous_messages": history[-6:],
        },
        ensure_ascii=False,
    )
    return system, user


def execute_job(session: Session, job_id: int, complete: CompleteFn | None = None) -> CrmOutreachJob:
    job = session.get(CrmOutreachJob, job_id)
    if job is None or job.status in {"completed", "cancelled"}:
        return job
    job.status = "running"
    session.flush()
    company = _company(session, job.outreach_company_id)
    items = json.loads(job.items_json)
    for item in items:
        if item["status"] == "generated":
            continue
        if item["status"] not in {"pending", "failed"}:
            continue
        member = session.get(CrmOutreachMember, item["member_id"])
        person = session.get(CrmPerson, item["person_id"]) if member else None
        try:
            if member is None or person is None:
                raise RuntimeError("Person is no longer in this outreach company")
            if not _eligible(member, job.include_unverified, job.kind):
                item["status"] = "skipped"
                continue
            system, user = person_prompt(session, company, person, job.kind)
            raw = _live_complete(session, system, user) if complete is None else complete(system, user)
            text = " ".join(str(raw or "").split())
            if not text:
                raise RuntimeError("The model returned an empty message")
            _store_message(session, member, job.kind, _stage_for(member, job.kind), text, source="ai")
            item["status"] = "generated"
            item["error"] = None
        except Exception as exc:
            item["status"] = "failed"
            item["error"] = str(exc)[:500]
        _recount(job, items)
        session.commit()
    _recount(job, items)
    job.status = "completed" if job.failed_count == 0 else "failed"
    session.commit()
    return job


def _live_complete(session: Session, system: str, user: str) -> str:
    from app.discovery.ai_query_planner import _active_chat_config, _chat_complete

    active = _active_chat_config(session)
    if active is None:
        raise RuntimeError("No active chat AI provider is configured")
    return _chat_complete(*active, system, user)


def _store_message(session: Session, member: CrmOutreachMember, kind: str, stage: int, body: str, source: str) -> CrmOutreachMessage:
    current = _current_message(session, member.id, kind, stage)
    version = 1
    if current is not None:
        current.is_current = False
        version = current.version + 1
    row = CrmOutreachMessage(member_id=member.id, kind=kind, stage=stage, body=body, version=version, is_current=True, source=source)
    session.add(row)
    session.flush()
    return row


def _recount(job: CrmOutreachJob, items: list[dict]) -> None:
    job.items_json = json.dumps(items)
    job.generated_count = sum(1 for item in items if item["status"] == "generated")
    job.failed_count = sum(1 for item in items if item["status"] == "failed")
    job.pending_count = sum(1 for item in items if item["status"] == "pending")
    job.skipped_count = job.skipped_count  # preserved from creation plus in-run skips stay in items


def retry_failed(session: Session, job_id: int, *, inline: bool = False) -> CrmOutreachJob:
    job = session.get(CrmOutreachJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    items = json.loads(job.items_json)
    failed = [item for item in items if item["status"] == "failed"]
    if not failed:
        raise HTTPException(status_code=409, detail="This job has no failed messages to retry")
    for item in failed:
        item["status"] = "pending"
        item["error"] = None
    _recount(job, items)
    job.status = "pending"
    job.error_message = None
    session.flush()
    if inline:
        execute_job(session, job.id)
    return job


def set_status(session: Session, member_id: int, status: str, source: str = "manual") -> CrmOutreachMember:
    if status not in OUTREACH_STATUSES:
        raise HTTPException(status_code=422, detail="Unknown outreach status")
    member = session.get(CrmOutreachMember, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Outreach member not found")
    member.status = status
    session.add(CrmOutreachStatusEvent(member_id=member.id, status=status, source=source))
    session.flush()
    return member


def open_linkedin(session: Session, member_id: int) -> dict:
    member = session.get(CrmOutreachMember, member_id, options=[selectinload(CrmOutreachMember.person)])
    if member is None:
        raise HTTPException(status_code=404, detail="Outreach member not found")
    company = _company(session, member.outreach_company_id)
    changed = False
    if company.mark_open_as_reached and member.status == "not_contacted" and linkedin_verified(member.person.linkedin_url):
        set_status(session, member.id, "connection_requested", source="linkedin_open")
        changed = True
    return {"linkedin_url": member.person.linkedin_url, "status": member.status, "status_changed": changed}


def edit_message(session: Session, message_id: int, body: str) -> CrmOutreachMessage:
    current = session.get(CrmOutreachMessage, message_id)
    if current is None or not current.is_current:
        raise HTTPException(status_code=404, detail="Current message not found")
    text = body.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Message text is required")
    member = session.get(CrmOutreachMember, current.member_id)
    return _store_message(session, member, current.kind, current.stage, text, source="edited")


def followup_due(session: Session, company: CrmOutreachCompany, member: CrmOutreachMember, now: datetime | None = None) -> int | None:
    if not company.followup_enabled or member.status in FOLLOWUP_BLOCKED or member.status == "do_not_contact":
        return None
    if _current_message(session, member.id, "outreach", 0) is None:
        return None
    days = json.loads(company.followup_days_json or "[]")
    if not isinstance(days, list) or not days:
        return None
    event = session.scalar(
        select(CrmOutreachStatusEvent)
        .where(CrmOutreachStatusEvent.member_id == member.id, CrmOutreachStatusEvent.status == member.status)
        .order_by(CrmOutreachStatusEvent.id.desc())
    )
    if event is None:
        return None
    moment = now or datetime.now(timezone.utc)
    created = event.created_at if event.created_at.tzinfo else event.created_at.replace(tzinfo=timezone.utc)
    age = moment - created
    if member.status == "connected" and company.followup_stages >= 1 and age >= timedelta(days=int(days[0])):
        return 1
    if member.status == "followup_1_sent" and company.followup_stages >= 2 and len(days) > 1 and age >= timedelta(days=int(days[1])):
        return 2
    return None


def stats(session: Session, outreach_id: int) -> dict:
    _company(session, outreach_id)
    members = session.scalars(
        select(CrmOutreachMember).where(CrmOutreachMember.outreach_company_id == outreach_id).options(selectinload(CrmOutreachMember.person))
    ).all()
    person_ids = [row.person_id for row in members]
    verified = sum(1 for row in members if linkedin_verified(row.person.linkedin_url))
    generated = session.scalar(
        select(func.count())
        .select_from(CrmOutreachMessage)
        .join(CrmOutreachMember)
        .where(
            CrmOutreachMember.outreach_company_id == outreach_id,
            CrmOutreachMessage.is_current.is_(True),
            CrmOutreachMessage.kind == "outreach",
        )
    ) or 0
    jobs = session.scalars(select(CrmOutreachJob).where(CrmOutreachJob.outreach_company_id == outreach_id)).all()
    return {
        "people": len(members),
        "linkedin_verified": verified,
        "messages_generated": int(generated),
        "messages_pending": sum(job.pending_count for job in jobs if job.status in {"pending", "queued", "running"}),
        "messages_failed": sum(job.failed_count for job in jobs if job.status != "completed"),
        "connection_requests": sum(1 for row in members if row.status == "connection_requested"),
        "first_messages": sum(1 for row in members if row.status == "first_message_sent"),
        "followups_sent": sum(1 for row in members if row.status in {"followup_1_sent", "followup_2_sent"}),
        "replies": sum(1 for row in members if row.status == "replied"),
        "interested": sum(1 for row in members if row.status == "interested"),
        "person_ids": person_ids,
    }

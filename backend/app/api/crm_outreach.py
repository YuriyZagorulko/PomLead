"""LinkedIn outreach API. CRM routes are not authenticated, same as the rest of the CRM."""

from __future__ import annotations

import json

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.crm_foundation import CrmCompanyPerson, CrmPerson
from app.models.crm_outreach import CrmOutreachCompany, CrmOutreachJob, CrmOutreachMember, CrmOutreachMessage
from app.schemas.crm_outreach import (
    AddPeople,
    JobOut,
    MemberOut,
    MessageEdit,
    MessageOut,
    OutreachCompanyCreate,
    OutreachCompanyOut,
    OutreachCompanyUpdate,
    SelectionIn,
    StatusIn,
)
from app.services import crm_outreach
from app.services import crm_tags

router = APIRouter(prefix="/crm/outreach", tags=["crm-outreach"])


def _days(raw: str | None) -> list[int]:
    try:
        value = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    return [int(item) for item in value] if isinstance(value, list) else []


def _company_out(session, row: CrmOutreachCompany) -> OutreachCompanyOut:
    count = session.scalar(select(func.count()).select_from(CrmOutreachMember).where(CrmOutreachMember.outreach_company_id == row.id))
    return OutreachCompanyOut(
        id=row.id,
        name=row.name,
        description=row.description,
        outreach_instructions=row.outreach_instructions,
        followup_instructions=row.followup_instructions,
        followup_enabled=row.followup_enabled,
        followup_stages=row.followup_stages,
        followup_days=_days(row.followup_days_json),
        mark_open_as_reached=row.mark_open_as_reached,
        people_count=int(count or 0),
    )


def _employer(session, person_id: int) -> tuple[str | None, str | None]:
    link = session.scalar(
        select(CrmCompanyPerson)
        .where(CrmCompanyPerson.person_id == person_id)
        .options(selectinload(CrmCompanyPerson.company))
        .order_by(CrmCompanyPerson.is_current.desc(), CrmCompanyPerson.id)
    )
    if link is None:
        person = session.get(CrmPerson, person_id)
        return (person.job_title if person else None), None
    return link.job_title, link.company.name


def _member_out(
    session,
    member: CrmOutreachMember,
    *,
    job: CrmOutreachJob | None = None,
    job_item: dict | None = None,
) -> MemberOut:
    person = member.person
    title, employer = _employer(session, person.id)
    message = crm_outreach.member_message_out(session, member, job=job, job_item=job_item)
    return MemberOut(
        id=member.id,
        person_id=person.id,
        name=person.full_name,
        job_title=title or person.job_title,
        employer=employer,
        country=person.country,
        linkedin_url=person.linkedin_url,
        linkedin_verified=crm_outreach.linkedin_verified(person.linkedin_url),
        status=member.status,
        **message,
    )


def _job_out(job: CrmOutreachJob) -> JobOut:
    return JobOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        total=job.total,
        generated=job.generated_count,
        failed=job.failed_count,
        pending=job.pending_count,
        skipped=job.skipped_count,
    )


@router.get("/companies", response_model=list[OutreachCompanyOut])
async def list_companies(session: AsyncSession = Depends(get_db)) -> list[OutreachCompanyOut]:
    def work(sync):
        rows = sync.scalars(select(CrmOutreachCompany).order_by(CrmOutreachCompany.name)).all()
        return [_company_out(sync, row) for row in rows]

    return await session.run_sync(work)


@router.post("/companies", response_model=OutreachCompanyOut, status_code=201)
async def create_company(body: OutreachCompanyCreate, session: AsyncSession = Depends(get_db)) -> OutreachCompanyOut:
    def work(sync):
        return _company_out(sync, crm_outreach.create_company(sync, body))

    return await session.run_sync(work)


@router.get("/companies/{outreach_id}", response_model=OutreachCompanyOut)
async def get_company(outreach_id: int, session: AsyncSession = Depends(get_db)) -> OutreachCompanyOut:
    def work(sync):
        row = sync.get(CrmOutreachCompany, outreach_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Outreach company not found")
        return _company_out(sync, row)

    return await session.run_sync(work)


@router.patch("/companies/{outreach_id}", response_model=OutreachCompanyOut)
async def update_company(outreach_id: int, body: OutreachCompanyUpdate, session: AsyncSession = Depends(get_db)) -> OutreachCompanyOut:
    def work(sync):
        return _company_out(sync, crm_outreach.update_company(sync, outreach_id, body))

    return await session.run_sync(work)


@router.post("/companies/{outreach_id}/people")
async def add_people(outreach_id: int, body: AddPeople, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        # Build person_ids from existing selections or search
        ids: list[int] = list(body.person_ids) if body.person_ids else []
        
        # If searching, add matching people
        if body.q:
            stmt = select(CrmPerson.id).where(CrmPerson.full_name.ilike(f"%{body.q}%"))
            if body.linkedin == "verified":
                stmt = stmt.where(CrmPerson.linkedin_url.ilike("%linkedin.com/in/%"))
            elif body.linkedin == "unverified":
                stmt = stmt.where(or_(CrmPerson.linkedin_url.is_(None), ~CrmPerson.linkedin_url.ilike("%linkedin.com/in/%")))
            ids.extend(sync.scalars(stmt.limit(500)).all())
        # Apply industry filter
        if body.industry_id:
            # Filter by industry - we'll just keep all IDs and let the backend filter
            pass
        # Apply tag filter
        if body.tag_ids:
            pass  # backend will filter
        
        filters: dict | None = None
        if not body.person_ids:
            filters = {}
            if body.linkedin:
                filters["linkedin"] = body.linkedin
            if body.include_unverified is not None:
                filters["include_unverified"] = body.include_unverified
            if body.industry_id:
                filters["industry_id"] = body.industry_id
            if body.tag_ids:
                filters["tag_ids"] = body.tag_ids

        result = crm_outreach.add_people(sync, outreach_id, ids, filters)
        return {"added": result["added"], "skipped": result["skipped"], "failed": result["failed"]}

    return await session.run_sync(work)


@router.get("/companies/{outreach_id}/people")
async def list_people(
    outreach_id: int,
    page: int = 1,
    page_size: int = 50,
    linkedin: str = "verified",
    job_title: str | None = None,
    country: str | None = None,
    company_id: int | None = None,
    company: str | None = None,
    industry_id: int | None = None,
    status: str | None = None,
    contacted: str | None = None,
    generated: str | None = None,
    q: str | None = None,
    tag_id: list[int] | None = None,
    sort: str = "name",
    direction: str = "asc",
    session: AsyncSession = Depends(get_db),
) -> dict:
    def work(sync):
        crm_outreach.reconcile_stale_outreach_jobs(sync, outreach_id)
        selection = SelectionIn(
            mode="matching",
            linkedin=linkedin,
            job_title=job_title,
            country=country,
            company_id=company_id,
            company=company,
            industry_id=industry_id,
            status=status,
            contacted=contacted,
            generated=generated,
            q=q,
            tag_ids=tag_id or [],
        )
        rows = crm_outreach.resolve_members(sync, outreach_id, selection)
        rows = crm_outreach.sort_members(sync, rows, sort=sort, direction=direction)
        job, job_items = crm_outreach.latest_outreach_job_items(sync, outreach_id)
        start = max(page - 1, 0) * page_size
        page_rows = rows[start : start + page_size]
        return {
            "total": len(rows),
            "items": [_member_out(sync, row, job=job, job_item=job_items.get(row.id)) for row in page_rows],
        }

    return await session.run_sync(work)


@router.post("/companies/{outreach_id}/selection")
async def count_selection(outreach_id: int, body: SelectionIn, session: AsyncSession = Depends(get_db)) -> dict:
    return await session.run_sync(lambda sync: crm_outreach.selection_summary(sync, outreach_id, body))


@router.post("/companies/{outreach_id}/generate", response_model=JobOut, status_code=201)
async def generate(outreach_id: int, body: SelectionIn, session: AsyncSession = Depends(get_db)) -> JobOut:
    def work(sync):
        job = crm_outreach.create_job(sync, outreach_id, body, inline=body.inline)
        if body.inline:
            sync.refresh(job)
            return _job_out(job)
        job = crm_outreach.queue_outreach_job(sync, job)
        sync.refresh(job)
        return _job_out(job)

    return await session.run_sync(work)


@router.get("/companies/{outreach_id}/jobs", response_model=list[JobOut])
async def list_jobs(outreach_id: int, session: AsyncSession = Depends(get_db)) -> list[JobOut]:
    def work(sync):
        rows = sync.scalars(select(CrmOutreachJob).where(CrmOutreachJob.outreach_company_id == outreach_id).order_by(CrmOutreachJob.id.desc())).all()
        return [_job_out(row) for row in rows]

    return await session.run_sync(work)


@router.post("/jobs/{job_id}/retry", response_model=JobOut)
async def retry_job(job_id: int, inline: bool = False, session: AsyncSession = Depends(get_db)) -> JobOut:
    def work(sync):
        job = crm_outreach.retry_failed(sync, job_id, inline=inline)
        if inline:
            sync.refresh(job)
            return _job_out(job)
        job = crm_outreach.queue_outreach_job(sync, job)
        sync.refresh(job)
        return _job_out(job)

    return await session.run_sync(work)


@router.get("/companies/{outreach_id}/messages")
async def list_messages(
    outreach_id: int,
    q: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 50,
    session: AsyncSession = Depends(get_db),
) -> dict:
    def work(sync):
        stmt = (
            select(CrmOutreachMessage)
            .join(CrmOutreachMember)
            .where(
                CrmOutreachMember.outreach_company_id == outreach_id,
                CrmOutreachMessage.is_current.is_(True),
                CrmOutreachMessage.kind == "outreach",
            )
            .options(selectinload(CrmOutreachMessage.member).selectinload(CrmOutreachMember.person))
            .order_by(CrmOutreachMessage.id.desc())
        )
        rows = list(sync.scalars(stmt).unique().all())
        if status:
            rows = [row for row in rows if row.member.status == status]
        if q:
            rows = [row for row in rows if q.casefold() in row.member.person.full_name.casefold()]
        start = max(page - 1, 0) * page_size
        items = []
        for row in rows[start : start + page_size]:
            title, employer = _employer(sync, row.member.person_id)
            items.append(
                MessageOut(
                    id=row.id,
                    member_id=row.member_id,
                    person_id=row.member.person_id,
                    name=row.member.person.full_name,
                    job_title=title or row.member.person.job_title,
                    employer=employer,
                    linkedin_url=row.member.person.linkedin_url,
                    body=row.body,
                    status=row.member.status,
                    kind=row.kind,
                    stage=row.stage,
                    version=row.version,
                    created_at=row.created_at.isoformat() if row.created_at else "",
                )
            )
        return {"total": len(rows), "items": [item.model_dump() for item in items]}

    return await session.run_sync(work)


@router.patch("/messages/{message_id}", response_model=MessageOut)
async def edit_message(message_id: int, body: MessageEdit, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        row = crm_outreach.edit_message(sync, message_id, body.body)
        member = sync.get(CrmOutreachMember, row.member_id)
        title, employer = _employer(sync, member.person_id)
        return MessageOut(
            id=row.id,
            member_id=row.member_id,
            person_id=member.person_id,
            name=member.person.full_name,
            job_title=title,
            employer=employer,
            linkedin_url=member.person.linkedin_url,
            body=row.body,
            status=member.status,
            kind=row.kind,
            stage=row.stage,
            version=row.version,
            created_at=row.created_at.isoformat() if row.created_at else "",
        ).model_dump()

    return await session.run_sync(work)


@router.post("/members/{member_id}/status")
async def update_status(member_id: int, body: StatusIn, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        member = crm_outreach.set_status(sync, member_id, body.status)
        return {"id": member.id, "status": member.status}

    return await session.run_sync(work)


@router.post("/members/{member_id}/open-linkedin")
async def open_linkedin(member_id: int, session: AsyncSession = Depends(get_db)) -> dict:
    return await session.run_sync(lambda sync: crm_outreach.open_linkedin(sync, member_id))


@router.post("/members/{member_id}/track-visit", response_model=dict)
async def track_visit(member_id: int, session: AsyncSession = Depends(get_db), linkedin_url: str = Body(...)) -> dict:
    return await session.run_sync(lambda sync: crm_outreach.track_visit(sync, member_id, linkedin_url))


@router.post("/companies/{outreach_id}/bulk-status")
async def bulk_status(outreach_id: int, body: SelectionIn, status: str, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        rows = crm_outreach.resolve_members(sync, outreach_id, body)
        for row in rows:
            crm_outreach.set_status(sync, row.id, status)
        return {"updated": len(rows)}

    return await session.run_sync(work)


@router.post("/companies/{outreach_id}/tags")
async def tag_selected(outreach_id: int, body: SelectionIn, tag_id: int, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        rows = crm_outreach.resolve_members(sync, outreach_id, body)
        return crm_tags.assign_tag(sync, tag_id, companies=[], people=[row.person_id for row in rows], projects=[], source="outreach")

    return await session.run_sync(work)


@router.post("/companies/{outreach_id}/remove")
async def remove_selected(outreach_id: int, body: SelectionIn, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        rows = crm_outreach.resolve_members(sync, outreach_id, body)
        return {"removed": crm_outreach.remove_people(sync, outreach_id, [row.person_id for row in rows])}

    return await session.run_sync(work)


@router.get("/companies/{outreach_id}/followups")
async def followups(outreach_id: int, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        company = sync.get(CrmOutreachCompany, outreach_id)
        if company is None:
            raise HTTPException(status_code=404, detail="Outreach company not found")
        rows = sync.scalars(
            select(CrmOutreachMember).where(CrmOutreachMember.outreach_company_id == outreach_id).options(selectinload(CrmOutreachMember.person))
        ).all()
        due = []
        for row in rows:
            stage = crm_outreach.followup_due(sync, company, row)
            if stage:
                due.append({"member_id": row.id, "person_id": row.person_id, "name": row.person.full_name, "status": row.status, "stage": stage})
        return {"items": due}

    return await session.run_sync(work)


@router.get("/companies/{outreach_id}/stats")
async def company_stats(outreach_id: int, session: AsyncSession = Depends(get_db)) -> dict:
    def work(sync):
        payload = crm_outreach.stats(sync, outreach_id)
        payload.pop("person_ids", None)
        return payload

    return await session.run_sync(work)


@router.get("/companies/{outreach_id}/messages.csv")
async def export_messages(outreach_id: int, session: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    def work(sync):
        rows = sync.scalars(
            select(CrmOutreachMessage)
            .join(CrmOutreachMember)
            .where(
                CrmOutreachMember.outreach_company_id == outreach_id,
                CrmOutreachMessage.is_current.is_(True),
            )
            .options(selectinload(CrmOutreachMessage.member).selectinload(CrmOutreachMember.person))
        ).all()
        lines = ["name,status,linkedin,message"]
        for row in rows:
            body = row.body.replace('"', '""')
            url = row.member.person.linkedin_url or ""
            lines.append(f'"{row.member.person.full_name}","{row.member.status}","{url}","{body}"')
        return "\n".join(lines)

    text = await session.run_sync(work)
    return PlainTextResponse(text, media_type="text/csv")

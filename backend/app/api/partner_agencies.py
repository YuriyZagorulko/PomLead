"""Partner Agencies API. Not authenticated, same as the rest of the CRM."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.partner_agencies import PartnerAgency
from app.schemas.partner_agencies import (
    ActivityOut,
    AgencyCreate,
    AgencyDetail,
    AgencyPage,
    AgencyUpdate,
    BulkIds,
    BulkStage,
    ContactIn,
    ContactOut,
    EventIn,
    ImportResult,
    PartnerMeta,
    StageIn,
)
from app.services import partner_agencies as svc

router = APIRouter(prefix="/partner-agencies", tags=["partner-agencies"])

MAX_IMPORT_BYTES = 5 * 1024 * 1024


async def _run(session: AsyncSession, work):
    try:
        return await session.run_sync(work)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="This change conflicts with existing data (duplicate website or primary contact).") from exc


def _filters(
    q: str | None = None,
    stage: list[str] = Query(default=[]),
    country: list[str] = Query(default=[]),
    platform: str | None = None,
    partnership: str | None = None,
    priority: str | None = None,
    action_due: bool = False,
    email_blocked: bool = False,
    id: list[int] = Query(default=[]),
    sort: str = "created_at",
    direction: str = "desc",
) -> svc.AgencyFilters:
    return svc.AgencyFilters(
        q=q or None,
        stage=[item for item in stage if item] or None,
        country=[item for item in country if item] or None,
        platform=platform or None,
        partnership=partnership or None,
        priority=priority or None,
        action_due=action_due,
        email_blocked=email_blocked,
        ids=id or None,
        sort=sort,
        direction=direction,
    )


# ---------------------------------------------------------------- meta


@router.get("/meta", response_model=PartnerMeta)
async def get_meta(session: AsyncSession = Depends(get_db)) -> PartnerMeta:
    return PartnerMeta(**await _run(session, svc.meta))


# ---------------------------------------------------------------- list & bulk


@router.get("", response_model=AgencyPage)
async def list_agencies(
    filters: svc.AgencyFilters = Depends(_filters),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
) -> AgencyPage:
    items, total = await _run(session, lambda sync: svc.list_page(sync, filters, page, page_size))
    return AgencyPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/ids", response_model=list[int])
async def matching_ids(filters: svc.AgencyFilters = Depends(_filters), session: AsyncSession = Depends(get_db)) -> list[int]:
    """All ids matching the filters, for "select all matching" in the table."""

    def work(sync):
        stmt = svc.agency_query(filters).with_only_columns(PartnerAgency.id)
        return list(sync.scalars(stmt).all())

    return await _run(session, work)


@router.get("/export/csv")
async def export_csv(filters: svc.AgencyFilters = Depends(_filters), session: AsyncSession = Depends(get_db)) -> Response:
    content = await _run(session, lambda sync: svc.export_csv(sync, filters))
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="partner-agencies.csv"'},
    )


@router.post("/import/csv", response_model=ImportResult)
async def import_csv(file: UploadFile = File(...), session: AsyncSession = Depends(get_db)) -> ImportResult:
    raw = await file.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSV file is larger than 5 MB")
    return ImportResult(**await _run(session, lambda sync: svc.import_csv(sync, raw)))


@router.post("/bulk/stage")
async def bulk_stage(body: BulkStage, session: AsyncSession = Depends(get_db)) -> dict:
    changed = await _run(session, lambda sync: svc.bulk_change_stage(sync, body.ids, body.stage))
    return {"changed": changed}


@router.post("/bulk/delete")
async def bulk_delete(body: BulkIds, session: AsyncSession = Depends(get_db)) -> dict:
    deleted = await _run(session, lambda sync: svc.delete_agencies(sync, body.ids))
    return {"deleted": deleted}


# ---------------------------------------------------------------- one agency


@router.post("", response_model=AgencyDetail, status_code=201)
async def create_agency(body: AgencyCreate, session: AsyncSession = Depends(get_db)) -> AgencyDetail:
    def work(sync):
        agency = svc.create_agency(sync, body)
        return svc.detail(sync, agency.id)

    return await _run(session, work)


@router.get("/{agency_id}", response_model=AgencyDetail)
async def get_agency(agency_id: int, session: AsyncSession = Depends(get_db)) -> AgencyDetail:
    return await _run(session, lambda sync: svc.detail(sync, agency_id))


@router.patch("/{agency_id}", response_model=AgencyDetail)
async def update_agency(agency_id: int, body: AgencyUpdate, session: AsyncSession = Depends(get_db)) -> AgencyDetail:
    def work(sync):
        svc.update_agency(sync, svc.get_agency(sync, agency_id), body)
        return svc.detail(sync, agency_id)

    return await _run(session, work)


@router.delete("/{agency_id}", status_code=204)
async def delete_agency(agency_id: int, session: AsyncSession = Depends(get_db)) -> Response:
    def work(sync):
        svc.get_agency(sync, agency_id)
        svc.delete_agencies(sync, [agency_id])

    await _run(session, work)
    return Response(status_code=204)


@router.post("/{agency_id}/stage", response_model=AgencyDetail)
async def set_stage(agency_id: int, body: StageIn, session: AsyncSession = Depends(get_db)) -> AgencyDetail:
    def work(sync):
        svc.change_stage(sync, svc.get_agency(sync, agency_id), body.stage, note=body.note)
        return svc.detail(sync, agency_id)

    return await _run(session, work)


@router.post("/{agency_id}/events", response_model=ActivityOut, status_code=201)
async def log_event(agency_id: int, body: EventIn, session: AsyncSession = Depends(get_db)) -> ActivityOut:
    def work(sync):
        agency = svc.get_agency(sync, agency_id)
        row = svc.log_event(sync, agency, body.type, body.text, body.contact_id)
        names = {contact.id: contact.full_name for contact in agency.contacts}
        return svc.activity_out(row, names)

    return await _run(session, work)


# ---------------------------------------------------------------- contacts


@router.post("/{agency_id}/contacts", response_model=ContactOut, status_code=201)
async def add_contact(agency_id: int, body: ContactIn, session: AsyncSession = Depends(get_db)) -> ContactOut:
    def work(sync):
        return svc.contact_out(svc.add_contact(sync, svc.get_agency(sync, agency_id), body))

    return await _run(session, work)


@router.patch("/contacts/{contact_id}", response_model=ContactOut)
async def update_contact(contact_id: int, body: ContactIn, session: AsyncSession = Depends(get_db)) -> ContactOut:
    def work(sync):
        return svc.contact_out(svc.update_contact(sync, svc.get_contact(sync, contact_id), body))

    return await _run(session, work)


@router.delete("/contacts/{contact_id}", status_code=204)
async def delete_contact(contact_id: int, session: AsyncSession = Depends(get_db)) -> Response:
    await _run(session, lambda sync: svc.delete_contact(sync, svc.get_contact(sync, contact_id)))
    return Response(status_code=204)

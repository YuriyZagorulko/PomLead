from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.crm_foundation import CrmCompany, CrmPerson, CrmProject
from app.models.crm_tags import CrmCompanyTag, CrmPersonTag, CrmProjectTag
from app.schemas.crm_tags import TagAssign, TagCreate, TagOut, TagUpdate
from app.services import crm_tags

router = APIRouter(prefix="/crm/tags", tags=["crm-tags"])


def _match(value: str) -> str:
    if value not in {"any", "all"}:
        raise HTTPException(status_code=422, detail="tag_match must be any or all")
    return value


@router.get("", response_model=list[TagOut])
async def list_tags(search: str | None = None, session: AsyncSession = Depends(get_db)) -> list[TagOut]:
    return await session.run_sync(lambda sync: crm_tags.list_tags(sync, search))


@router.post("", response_model=TagOut, status_code=201)
async def create_tag(body: TagCreate, session: AsyncSession = Depends(get_db)) -> TagOut:
    def work(sync):
        tag = crm_tags.create_tag(
            sync,
            name=body.name,
            color=body.color,
            description=body.description,
            tag_type=body.tag_type,
            slug=body.slug,
        )
        return crm_tags.tag_out(sync, tag, with_counts=True)

    return await session.run_sync(work)


@router.patch("/{tag_id}", response_model=TagOut)
async def update_tag(tag_id: int, body: TagUpdate, session: AsyncSession = Depends(get_db)) -> TagOut:
    def work(sync):
        tag = crm_tags.update_tag(sync, tag_id, name=body.name, color=body.color, description=body.description, tag_type=body.tag_type)
        return crm_tags.tag_out(sync, tag, with_counts=True)

    return await session.run_sync(work)


@router.delete("/{tag_id}", status_code=204)
async def delete_tag(tag_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await session.run_sync(lambda sync: crm_tags.delete_tag(sync, tag_id))


@router.post("/{tag_id}/assign", response_model=TagOut)
async def assign_tag(tag_id: int, body: TagAssign, session: AsyncSession = Depends(get_db)) -> TagOut:
    return await session.run_sync(
        lambda sync: crm_tags.assign_tag(
            sync,
            tag_id,
            companies=body.company_ids,
            people=body.person_ids,
            projects=body.project_ids,
        )
    )


async def _named(session: AsyncSession, model, link_model, entity_column, tag_id: int, label: str) -> list[dict]:
    rows = (
        await session.execute(
            select(model.id, label).join(link_model, entity_column == model.id).where(link_model.tag_id == tag_id).order_by(model.id)
        )
    ).all()
    return [{"id": row[0], "name": row[1]} for row in rows]


@router.get("/{tag_id}/companies")
async def companies_for_tag(tag_id: int, session: AsyncSession = Depends(get_db)) -> list[dict]:
    return await _named(session, CrmCompany, CrmCompanyTag, CrmCompanyTag.company_id, tag_id, CrmCompany.name)


@router.get("/{tag_id}/people")
async def people_for_tag(tag_id: int, session: AsyncSession = Depends(get_db)) -> list[dict]:
    return await _named(session, CrmPerson, CrmPersonTag, CrmPersonTag.person_id, tag_id, CrmPerson.full_name)


@router.get("/{tag_id}/projects")
async def projects_for_tag(tag_id: int, session: AsyncSession = Depends(get_db)) -> list[dict]:
    return await _named(session, CrmProject, CrmProjectTag, CrmProjectTag.project_id, tag_id, CrmProject.name)


@router.delete("/companies/{company_id}/{tag_id}", status_code=204)
async def remove_company_tag(company_id: int, tag_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await session.run_sync(lambda sync: crm_tags.remove_tag(sync, "company", company_id, tag_id))


@router.delete("/people/{person_id}/{tag_id}", status_code=204)
async def remove_person_tag(person_id: int, tag_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await session.run_sync(lambda sync: crm_tags.remove_tag(sync, "person", person_id, tag_id))


@router.delete("/projects/{project_id}/{tag_id}", status_code=204)
async def remove_project_tag(project_id: int, tag_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await session.run_sync(lambda sync: crm_tags.remove_tag(sync, "project", project_id, tag_id))


def parse_tag_filter(tag_id: list[int] | None, tag_match: str) -> tuple[list[int], str]:
    return list(dict.fromkeys(tag_id or [])), _match(tag_match or "any")

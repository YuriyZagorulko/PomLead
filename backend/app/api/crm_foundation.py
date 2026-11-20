from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.crm_foundation import (
    CompanyDetail,
    CompanyPersonLinkCreate,
    CompanyPersonLinkOut,
    CompanyPersonLinkUpdate,
    CompanyProjectLinkCreate,
    CompanyProjectLinkOut,
    CompanyProjectLinkUpdate,
    CompanyUpdate,
    CompanyWrite,
    CrmDashboard,
    CrmFacets,
    ImportResult,
    LookupCreate,
    LookupOut,
    LookupUpdate,
    PageCompanies,
    PagePeople,
    PageProjects,
    PersonCompanyLinkCreate,
    PersonDetail,
    PersonProjectLinkCreate,
    PersonUpdate,
    PersonWrite,
    ProjectCompanyLinkCreate,
    ProjectDetail,
    ProjectPersonLinkCreate,
    ProjectPersonLinkOut,
    ProjectPersonLinkUpdate,
    ProjectUpdate,
    ProjectWrite,
)
from app.services import crm_foundation as crm

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("/dashboard", response_model=CrmDashboard)
async def crm_dashboard(session: AsyncSession = Depends(get_db)) -> CrmDashboard:
    return await crm.dashboard(session)


@router.get("/facets", response_model=CrmFacets)
async def crm_facets(session: AsyncSession = Depends(get_db)) -> CrmFacets:
    return await crm.facets(session)


@router.get("/lookups", response_model=list[LookupOut])
async def list_lookups(
    kind: str | None = None,
    include_inactive: bool = False,
    session: AsyncSession = Depends(get_db),
) -> list[LookupOut]:
    return await crm.list_lookups(session, kind, include_inactive)


@router.post("/lookups", response_model=LookupOut, status_code=201)
async def create_lookup(payload: LookupCreate, session: AsyncSession = Depends(get_db)) -> LookupOut:
    return await crm.create_lookup(session, payload)


@router.patch("/lookups/{lookup_id}", response_model=LookupOut)
async def update_lookup(lookup_id: int, payload: LookupUpdate, session: AsyncSession = Depends(get_db)) -> LookupOut:
    return await crm.update_lookup(session, lookup_id, payload)


@router.get("/companies/export/csv")
async def export_companies(
    search: str | None = None,
    country: str | None = None,
    industry_id: int | None = None,
    company_type_id: int | None = None,
    identification_status: str | None = None,
    sort: str = "name",
    direction: str = "asc",
    session: AsyncSession = Depends(get_db),
):
    return await crm.export_companies_csv(
        session,
        search=search,
        country=country,
        industry_id=industry_id,
        company_type_id=company_type_id,
        identification_status=identification_status,
        sort=sort,
        direction=direction,
    )


@router.post("/companies/import/csv", response_model=ImportResult)
async def import_companies(file: UploadFile = File(...), session: AsyncSession = Depends(get_db)) -> ImportResult:
    return await crm.import_companies_csv(session, await file.read())


@router.get("/companies", response_model=PageCompanies)
async def list_companies(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = None,
    country: str | None = None,
    industry_id: int | None = None,
    company_type_id: int | None = None,
    identification_status: str | None = None,
    tag_id: list[int] = Query(default=[]),
    tag_match: str = "any",
    sort: str = "name",
    direction: str = "asc",
    session: AsyncSession = Depends(get_db),
) -> PageCompanies:
    from app.api.crm_tags import parse_tag_filter

    tags, match = parse_tag_filter(tag_id, tag_match)
    return await crm.list_companies(
        session,
        page=page,
        page_size=page_size,
        search=search,
        country=country,
        industry_id=industry_id,
        company_type_id=company_type_id,
        identification_status=identification_status,
        tag_ids=tags,
        tag_match=match,
        sort=sort,
        direction=direction,
    )


@router.post("/companies", response_model=CompanyDetail, status_code=201)
async def create_company(payload: CompanyWrite, session: AsyncSession = Depends(get_db)) -> CompanyDetail:
    return await crm.create_company(session, payload)


@router.get("/companies/{company_id}", response_model=CompanyDetail)
async def get_company(company_id: int, session: AsyncSession = Depends(get_db)) -> CompanyDetail:
    return await crm.get_company(session, company_id)


@router.patch("/companies/{company_id}", response_model=CompanyDetail)
async def update_company(company_id: int, payload: CompanyUpdate, session: AsyncSession = Depends(get_db)) -> CompanyDetail:
    return await crm.update_company(session, company_id, payload)


@router.delete("/companies/{company_id}", status_code=204)
async def delete_company(company_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_company(session, company_id)


@router.post("/companies/{company_id}/people", response_model=CompanyPersonLinkOut, status_code=201)
async def link_company_person(
    company_id: int, payload: CompanyPersonLinkCreate, session: AsyncSession = Depends(get_db)
) -> CompanyPersonLinkOut:
    return await crm.link_company_person(session, **crm.link_from_company_person(company_id, payload))


@router.patch("/companies/{company_id}/people/{link_id}", response_model=CompanyPersonLinkOut)
async def update_company_person(
    company_id: int, link_id: int, payload: CompanyPersonLinkUpdate, session: AsyncSession = Depends(get_db)
) -> CompanyPersonLinkOut:
    return await crm.update_company_person(session, link_id, payload, company_id=company_id)


@router.delete("/companies/{company_id}/people/{link_id}", status_code=204)
async def delete_company_person(company_id: int, link_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_company_person(session, link_id, company_id=company_id)


@router.post("/companies/{company_id}/projects", response_model=CompanyProjectLinkOut, status_code=201)
async def link_company_project(
    company_id: int, payload: CompanyProjectLinkCreate, session: AsyncSession = Depends(get_db)
) -> CompanyProjectLinkOut:
    return await crm.link_company_project(session, **crm.link_from_company_project(company_id, payload))


@router.patch("/companies/{company_id}/projects/{link_id}", response_model=CompanyProjectLinkOut)
async def update_company_project(
    company_id: int, link_id: int, payload: CompanyProjectLinkUpdate, session: AsyncSession = Depends(get_db)
) -> CompanyProjectLinkOut:
    return await crm.update_company_project(session, link_id, payload, company_id=company_id)


@router.delete("/companies/{company_id}/projects/{link_id}", status_code=204)
async def delete_company_project(company_id: int, link_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_company_project(session, link_id, company_id=company_id)


@router.get("/projects/export/csv")
async def export_projects(
    search: str | None = None,
    project_type_id: int | None = None,
    industry_id: int | None = None,
    status_id: int | None = None,
    company_id: int | None = None,
    identification_status: str | None = None,
    sort: str = "name",
    direction: str = "asc",
    session: AsyncSession = Depends(get_db),
):
    return await crm.export_projects_csv(
        session,
        search=search,
        project_type_id=project_type_id,
        industry_id=industry_id,
        status_id=status_id,
        company_id=company_id,
        identification_status=identification_status,
        sort=sort,
        direction=direction,
    )


@router.post("/projects/import/csv", response_model=ImportResult)
async def import_projects(file: UploadFile = File(...), session: AsyncSession = Depends(get_db)) -> ImportResult:
    return await crm.import_projects_csv(session, await file.read())


@router.get("/projects", response_model=PageProjects)
async def list_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = None,
    project_type_id: int | None = None,
    industry_id: int | None = None,
    status_id: int | None = None,
    company_id: int | None = None,
    identification_status: str | None = None,
    tag_id: list[int] = Query(default=[]),
    tag_match: str = "any",
    sort: str = "name",
    direction: str = "asc",
    session: AsyncSession = Depends(get_db),
) -> PageProjects:
    from app.api.crm_tags import parse_tag_filter

    tags, match = parse_tag_filter(tag_id, tag_match)
    return await crm.list_projects(
        session,
        page=page,
        page_size=page_size,
        search=search,
        project_type_id=project_type_id,
        industry_id=industry_id,
        status_id=status_id,
        identification_status=identification_status,
        company_id=company_id,
        tag_ids=tags,
        tag_match=match,
        sort=sort,
        direction=direction,
    )


@router.post("/projects", response_model=ProjectDetail, status_code=201)
async def create_project(payload: ProjectWrite, session: AsyncSession = Depends(get_db)) -> ProjectDetail:
    return await crm.create_project(session, payload)


@router.get("/projects/{project_id}", response_model=ProjectDetail)
async def get_project(project_id: int, session: AsyncSession = Depends(get_db)) -> ProjectDetail:
    return await crm.get_project(session, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectDetail)
async def update_project(project_id: int, payload: ProjectUpdate, session: AsyncSession = Depends(get_db)) -> ProjectDetail:
    return await crm.update_project(session, project_id, payload)


@router.delete("/projects/{project_id}", status_code=204)
async def delete_project(project_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_project(session, project_id)


@router.post("/projects/{project_id}/companies", response_model=CompanyProjectLinkOut, status_code=201)
async def link_project_company(
    project_id: int, payload: ProjectCompanyLinkCreate, session: AsyncSession = Depends(get_db)
) -> CompanyProjectLinkOut:
    return await crm.link_company_project(session, **crm.link_from_project_company(project_id, payload))


@router.delete("/projects/{project_id}/companies/{link_id}", status_code=204)
async def delete_project_company(project_id: int, link_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_company_project(session, link_id, project_id=project_id)


@router.post("/projects/{project_id}/people", response_model=ProjectPersonLinkOut, status_code=201)
async def link_project_person(
    project_id: int, payload: ProjectPersonLinkCreate, session: AsyncSession = Depends(get_db)
) -> ProjectPersonLinkOut:
    return await crm.link_project_person(session, **crm.link_from_project_person(project_id, payload))


@router.patch("/projects/{project_id}/people/{link_id}", response_model=ProjectPersonLinkOut)
async def update_project_person(
    project_id: int, link_id: int, payload: ProjectPersonLinkUpdate, session: AsyncSession = Depends(get_db)
) -> ProjectPersonLinkOut:
    return await crm.update_project_person(session, link_id, payload, project_id=project_id)


@router.delete("/projects/{project_id}/people/{link_id}", status_code=204)
async def delete_project_person(project_id: int, link_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_project_person(session, link_id, project_id=project_id)


@router.get("/people/export/csv")
async def export_people(
    search: str | None = None,
    country: str | None = None,
    job_title: str | None = None,
    company_id: int | None = None,
    sort: str = "full_name",
    direction: str = "asc",
    session: AsyncSession = Depends(get_db),
):
    return await crm.export_people_csv(
        session,
        search=search,
        country=country,
        job_title=job_title,
        company_id=company_id,
        sort=sort,
        direction=direction,
    )


@router.post("/people/import/csv", response_model=ImportResult)
async def import_people(file: UploadFile = File(...), session: AsyncSession = Depends(get_db)) -> ImportResult:
    return await crm.import_people_csv(session, await file.read())


@router.get("/people", response_model=PagePeople)
async def list_people(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = None,
    country: str | None = None,
    job_title: str | None = None,
    company_id: int | None = None,
    tag_id: list[int] = Query(default=[]),
    tag_match: str = "any",
    sort: str = "full_name",
    direction: str = "asc",
    session: AsyncSession = Depends(get_db),
) -> PagePeople:
    from app.api.crm_tags import parse_tag_filter

    tags, match = parse_tag_filter(tag_id, tag_match)
    return await crm.list_people(
        session,
        page=page,
        page_size=page_size,
        search=search,
        country=country,
        job_title=job_title,
        company_id=company_id,
        tag_ids=tags,
        tag_match=match,
        sort=sort,
        direction=direction,
    )


@router.post("/people", response_model=PersonDetail, status_code=201)
async def create_person(payload: PersonWrite, session: AsyncSession = Depends(get_db)) -> PersonDetail:
    return await crm.create_person(session, payload)


@router.get("/people/{person_id}", response_model=PersonDetail)
async def get_person(person_id: int, session: AsyncSession = Depends(get_db)) -> PersonDetail:
    return await crm.get_person(session, person_id)


@router.patch("/people/{person_id}", response_model=PersonDetail)
async def update_person(person_id: int, payload: PersonUpdate, session: AsyncSession = Depends(get_db)) -> PersonDetail:
    return await crm.update_person(session, person_id, payload)


@router.delete("/people/{person_id}", status_code=204)
async def delete_person(person_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_person(session, person_id)


@router.post("/people/{person_id}/companies", response_model=CompanyPersonLinkOut, status_code=201)
async def link_person_company(
    person_id: int, payload: PersonCompanyLinkCreate, session: AsyncSession = Depends(get_db)
) -> CompanyPersonLinkOut:
    return await crm.link_company_person(session, **crm.link_from_person_company(person_id, payload))


@router.delete("/people/{person_id}/companies/{link_id}", status_code=204)
async def delete_person_company(person_id: int, link_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_company_person(session, link_id, person_id=person_id)


@router.post("/people/{person_id}/projects", response_model=ProjectPersonLinkOut, status_code=201)
async def link_person_project(
    person_id: int, payload: PersonProjectLinkCreate, session: AsyncSession = Depends(get_db)
) -> ProjectPersonLinkOut:
    return await crm.link_project_person(session, **crm.link_from_person_project(person_id, payload))


@router.delete("/people/{person_id}/projects/{link_id}", status_code=204)
async def delete_person_project(person_id: int, link_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await crm.delete_project_person(session, link_id, person_id=person_id)

from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import HTTPException
from pydantic import ValidationError
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.crm_validation import (
    LOOKUP_KINDS,
    clean_text,
    dedupe_key,
    dump_json,
    load_json_list,
    load_json_object,
    pair_email_status,
    parse_data_status,
    parse_email,
    parse_employee_count,
    parse_http_url,
    parse_identification_status,
    parse_iso_date,
    parse_provenance,
    parse_year,
    slugify,
    split_multi,
)
from app.models.crm_tags import CrmCompanyTag, CrmPersonTag, CrmProjectTag
from app.models.crm_foundation import (
    CrmCompany,
    CrmCompanyPerson,
    CrmCompanyProject,
    CrmLookupValue,
    CrmPerson,
    CrmProject,
    CrmProjectPerson,
)
from app.schemas.crm_tags import TagOut
from app.schemas.crm_foundation import (
    CompanyBrief,
    CompanyDetail,
    CompanyListItem,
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
    ImportRowError,
    LookupCreate,
    LookupOut,
    LookupUpdate,
    PageCompanies,
    PagePeople,
    PageProjects,
    PersonBrief,
    PersonCompanyRef,
    PersonDetail,
    PersonListItem,
    PersonProjectLinkCreate,
    PersonUpdate,
    PersonWrite,
    ProjectBrief,
    ProjectCompanyLinkCreate,
    ProjectDetail,
    ProjectListItem,
    ProjectPersonLinkCreate,
    ProjectPersonLinkOut,
    ProjectPersonLinkUpdate,
    ProjectUpdate,
    ProjectWrite,
    RecentRecord,
    SourceLink,
)

COMPANY_SORTS = {"name": CrmCompany.name, "country": CrmCompany.country, "created_at": CrmCompany.created_at, "updated_at": CrmCompany.updated_at}
PROJECT_SORTS = {"name": CrmProject.name, "created_at": CrmProject.created_at, "updated_at": CrmProject.updated_at, "launch_date": CrmProject.launch_date}
PEOPLE_SORTS = {"full_name": CrmPerson.full_name, "job_title": CrmPerson.job_title, "country": CrmPerson.country, "created_at": CrmPerson.created_at, "updated_at": CrmPerson.updated_at}


def _fail(exc: ValueError) -> None:
    raise HTTPException(status_code=422, detail=str(exc)) from exc


def _checked(func, *args):
    try:
        return func(*args)
    except ValueError as exc:
        _fail(exc)


def _limit(value: object | None, max_len: int, label: str) -> str | None:
    text = clean_text(value)
    if text and len(text) > max_len:
        raise HTTPException(status_code=422, detail=f"{label} is too long")
    return text


def _require(value: object | None, label: str) -> str:
    text = clean_text(value)
    if not text:
        raise HTTPException(status_code=422, detail=f"{label} is required")
    return text


def _contains(column, term: str):
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


def _sort_column(name: str, allowed: dict, default: str):
    if name not in allowed:
        raise HTTPException(status_code=422, detail="Invalid sort field")
    return allowed[name]


def _direction(value: str) -> str:
    if value not in {"asc", "desc"}:
        raise HTTPException(status_code=422, detail="Invalid sort direction")
    return value


def _lookup_out(row: CrmLookupValue | None) -> LookupOut | None:
    if row is None:
        return None
    return LookupOut.model_validate(row)


def _sources_out(raw: str | None) -> list[SourceLink]:
    items: list[SourceLink] = []
    for item in load_json_list(raw):
        if isinstance(item, dict) and clean_text(item.get("label")):
            items.append(SourceLink(label=str(item["label"]).strip(), url=clean_text(item.get("url"))))
    return items


def _string_list(raw: str | None) -> list[str]:
    return [str(item) for item in load_json_list(raw) if isinstance(item, str) and clean_text(item)]


def _load_email_entries(raw: str | None) -> list[dict]:
    entries: list[dict] = []
    for item in load_json_list(raw):
        if isinstance(item, str) and clean_text(item):
            entries.append({"email": str(item).strip(), "status": "unknown"})
        elif isinstance(item, dict) and clean_text(item.get("email")):
            entries.append({"email": str(item["email"]).strip(), "status": item.get("status") or "unknown"})
    return entries


def _provenance_out(raw: str | None) -> dict | None:
    cleaned: dict[str, dict[str, str]] = {}
    for key, value in load_json_object(raw).items():
        if isinstance(value, dict):
            item = {str(name): str(text) for name, text in value.items() if clean_text(text)}
            if item:
                cleaned[str(key)] = item
    return cleaned or None


def _custom_out(raw: str | None) -> dict[str, str]:
    return {str(key): str(value) for key, value in load_json_object(raw).items()}


def _sources_json(sources: list[SourceLink] | list[dict]) -> str | None:
    cleaned = []
    for source in sources:
        data = source if isinstance(source, dict) else source.model_dump()
        label = _require(data.get("label"), "Source label")
        url = _checked(parse_http_url, data.get("url"))
        cleaned.append({"label": label, "url": url})
    return dump_json(cleaned)


def _custom_json(fields: dict[str, str] | None) -> str | None:
    cleaned: dict[str, str] = {}
    for key, value in (fields or {}).items():
        name = _limit(key, 64, "Custom field name")
        if not name:
            continue
        cleaned[name] = _limit(value, 2000, "Custom field value") or ""
    return dump_json(cleaned)


def _technologies(values: list[str] | None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in values or []:
        text = _limit(item, 64, "Technology")
        if not text:
            continue
        marker = text.casefold()
        if marker in seen:
            continue
        seen.add(marker)
        result.append(text)
    if len(result) > 50:
        raise HTTPException(status_code=422, detail="Too many technologies")
    return result


def _email_items(additional) -> list[dict]:
    items: list[dict] = []
    for item in additional or []:
        if isinstance(item, str):
            items.append({"email": item})
        elif isinstance(item, dict):
            items.append(item)
        else:
            items.append({"email": item.email, "status": item.status})
    return items


def _stored_emails(primary, additional, *, status, status_was_set: bool) -> tuple[str | None, str, list[dict]]:
    try:
        address = parse_email(primary)
        paired, verification = pair_email_status(address, status, status_was_set=status_was_set)
    except ValueError as exc:
        _fail(exc)
        return None, "not_found", []
    extras: list[dict] = []
    seen: set[str] = set()
    if paired:
        seen.add(paired)
    for item in _email_items(additional):
        try:
            email = parse_email(item.get("email"))
            if email is None or email in seen:
                continue
            _, item_status = pair_email_status(email, item.get("status"), status_was_set="status" in item)
        except ValueError as exc:
            _fail(exc)
            return None, "not_found", []
        seen.add(email)
        extras.append({"email": email, "status": item_status})
    if len(extras) > 20:
        raise HTTPException(status_code=422, detail="Too many email addresses")
    return paired, verification, extras


def _dates(start: date | None, end: date | None) -> None:
    if start and end and end < start:
        raise HTTPException(status_code=422, detail="end_date cannot be before start_date")


def _full_name(first: str | None, last: str | None, full: str | None) -> str:
    explicit = _limit(full, 256, "Full name")
    if explicit:
        return explicit
    composed = " ".join(part for part in [_limit(first, 128, "First name"), _limit(last, 128, "Last name")] if part)
    if not composed:
        raise HTTPException(status_code=422, detail="A name is required")
    return composed


def _person_brief(person: CrmPerson) -> PersonBrief:
    return PersonBrief(
        id=person.id,
        full_name=person.full_name,
        job_title=person.job_title,
        primary_email=person.primary_email,
        linkedin_url=person.linkedin_url,
    )


def _company_brief(company: CrmCompany) -> CompanyBrief:
    return CompanyBrief(id=company.id, name=company.name)


def _project_brief(project: CrmProject) -> ProjectBrief:
    return ProjectBrief(id=project.id, name=project.name)


def company_person_out(link: CrmCompanyPerson, *, company: CrmCompany, person: CrmPerson) -> CompanyPersonLinkOut:
    return CompanyPersonLinkOut(
        id=link.id,
        job_title=link.job_title,
        department=link.department,
        relationship_type=link.relationship_type,
        is_current=link.is_current,
        start_date=link.start_date,
        end_date=link.end_date,
        notes=link.notes,
        company=_company_brief(company),
        person=_person_brief(person),
    )


def company_project_out(link: CrmCompanyProject, *, company: CrmCompany, project: CrmProject) -> CompanyProjectLinkOut:
    return CompanyProjectLinkOut(
        id=link.id,
        relationship_type=link.relationship_type,
        notes=link.notes,
        company=_company_brief(company),
        project=_project_brief(project),
    )


def project_person_out(link: CrmProjectPerson, *, project: CrmProject, person: CrmPerson) -> ProjectPersonLinkOut:
    return ProjectPersonLinkOut(
        id=link.id,
        role=link.role,
        notes=link.notes,
        project=_project_brief(project),
        person=_person_brief(person),
    )


def _tag_refs(record) -> list[TagOut]:
    refs: list[TagOut] = []
    for link in record.__dict__.get("tag_links") or []:
        tag = getattr(link, "tag", None)
        if tag is None:
            continue
        refs.append(
            TagOut(
                id=tag.id,
                name=tag.name,
                slug=tag.slug,
                color=tag.color,
                description=tag.description,
                tag_type=tag.tag_type,
                is_system=bool(tag.is_system),
            )
        )
    return refs


def company_list_item(company: CrmCompany) -> CompanyListItem:
    return CompanyListItem(
        id=company.id,
        name=company.name,
        website=company.website,
        country=company.country,
        city=company.city,
        company_type=_lookup_out(company.company_type),
        industry=_lookup_out(company.industry),
        general_email=company.general_email,
        general_email_status=company.general_email_status,
        source=company.source,
        data_status=company.data_status,
        identification_status=company.identification_status,
        tags=_tag_refs(company),
        created_at=company.created_at,
        updated_at=company.updated_at,
    )


def company_detail(company: CrmCompany) -> CompanyDetail:
    base = company_list_item(company).model_dump()
    return CompanyDetail(
        **base,
        description=company.description,
        business_activity=company.business_activity,
        founded_year=company.founded_year,
        employee_count=company.employee_count,
        employee_range=company.employee_range,
        linkedin_url=company.linkedin_url,
        additional_emails=_load_email_entries(company.additional_emails_json),
        phone=company.phone,
        notes=company.notes,
        sources=_sources_out(company.sources_json),
        custom_fields=_custom_out(company.custom_fields_json),
        provenance=_provenance_out(company.provenance_json),
        people=[
            company_person_out(link, company=company, person=link.person)
            for link in sorted(company.people_links, key=lambda item: item.id)
        ],
        projects=[
            company_project_out(link, company=company, project=link.project)
            for link in sorted(company.project_links, key=lambda item: item.id)
        ],
    )


def project_list_item(project: CrmProject) -> ProjectListItem:
    return ProjectListItem(
        id=project.id,
        name=project.name,
        website=project.website,
        project_type=_lookup_out(project.project_type),
        industry=_lookup_out(project.industry),
        status=_lookup_out(project.status),
        launch_date=project.launch_date,
        source=project.source,
        data_status=project.data_status,
        identification_status=project.identification_status,
        companies=[_company_brief(link.company) for link in sorted(project.company_links, key=lambda item: item.id)],
        tags=_tag_refs(project),
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def project_detail(project: CrmProject) -> ProjectDetail:
    base = project_list_item(project).model_dump()
    return ProjectDetail(
        **base,
        description=project.description,
        technologies=_string_list(project.technologies_json),
        linkedin_url=project.linkedin_url,
        notes=project.notes,
        sources=_sources_out(project.sources_json),
        custom_fields=_custom_out(project.custom_fields_json),
        provenance=_provenance_out(project.provenance_json),
        company_links=[
            company_project_out(link, company=link.company, project=project)
            for link in sorted(project.company_links, key=lambda item: item.id)
        ],
        people=[
            project_person_out(link, project=project, person=link.person)
            for link in sorted(project.people_links, key=lambda item: item.id)
        ],
    )


def person_list_item(person: CrmPerson) -> PersonListItem:
    return PersonListItem(
        id=person.id,
        full_name=person.full_name,
        first_name=person.first_name,
        last_name=person.last_name,
        job_title=person.job_title,
        primary_email=person.primary_email,
        primary_email_status=person.primary_email_status,
        linkedin_url=person.linkedin_url,
        country=person.country,
        city=person.city,
        source=person.source,
        data_status=person.data_status,
        companies=[
            PersonCompanyRef(link_id=link.id, id=link.company.id, name=link.company.name, job_title=link.job_title)
            for link in sorted(person.company_links, key=lambda item: item.id)
        ],
        tags=_tag_refs(person),
        created_at=person.created_at,
        updated_at=person.updated_at,
    )


def person_detail(person: CrmPerson) -> PersonDetail:
    base = person_list_item(person).model_dump()
    return PersonDetail(
        **base,
        description=person.description,
        responsibilities=person.responsibilities,
        additional_emails=_load_email_entries(person.additional_emails_json),
        phone=person.phone,
        notes=person.notes,
        sources=_sources_out(person.sources_json),
        custom_fields=_custom_out(person.custom_fields_json),
        provenance=_provenance_out(person.provenance_json),
        company_links=[
            company_person_out(link, company=link.company, person=person)
            for link in sorted(person.company_links, key=lambda item: item.id)
        ],
        projects=[
            project_person_out(link, project=link.project, person=person)
            for link in sorted(person.project_links, key=lambda item: item.id)
        ],
    )


async def _lookup_row(session: AsyncSession, lookup_id: int | None, kind: str, *, allow_inactive_id: int | None = None) -> None:
    if lookup_id is None:
        return
    row = await session.get(CrmLookupValue, lookup_id)
    label = kind.replace("_", " ")
    if row is None or row.kind != kind:
        raise HTTPException(status_code=422, detail=f"Unknown {label}")
    if not row.is_active and lookup_id != allow_inactive_id:
        raise HTTPException(status_code=422, detail=f"This {label} is disabled")


async def lookup_id_by_name(session: AsyncSession, kind: str, name: object | None) -> int | None:
    text = clean_text(name)
    if text is None:
        return None
    row = await session.scalar(
        select(CrmLookupValue).where(CrmLookupValue.kind == kind, func.lower(CrmLookupValue.name) == text.casefold())
    )
    label = kind.replace("_", " ")
    if row is None:
        raise HTTPException(status_code=422, detail=f"Unknown {label}: {text}")
    if not row.is_active:
        raise HTTPException(status_code=422, detail=f"Disabled {label}: {text}")
    return row.id


def _company_load():
    return (
        selectinload(CrmCompany.company_type),
        selectinload(CrmCompany.industry),
        selectinload(CrmCompany.people_links).selectinload(CrmCompanyPerson.person),
        selectinload(CrmCompany.project_links).selectinload(CrmCompanyProject.project),
        selectinload(CrmCompany.tag_links).selectinload(CrmCompanyTag.tag),
    )


def _project_load():
    return (
        selectinload(CrmProject.project_type),
        selectinload(CrmProject.industry),
        selectinload(CrmProject.status),
        selectinload(CrmProject.company_links).selectinload(CrmCompanyProject.company),
        selectinload(CrmProject.people_links).selectinload(CrmProjectPerson.person),
        selectinload(CrmProject.tag_links).selectinload(CrmProjectTag.tag),
    )


def _person_load():
    return (
        selectinload(CrmPerson.company_links).selectinload(CrmCompanyPerson.company),
        selectinload(CrmPerson.project_links).selectinload(CrmProjectPerson.project),
        selectinload(CrmPerson.tag_links).selectinload(CrmPersonTag.tag),
    )


async def _company(session: AsyncSession, company_id: int) -> CrmCompany:
    row = await session.scalar(select(CrmCompany).where(CrmCompany.id == company_id).options(*_company_load()))
    if row is None:
        raise HTTPException(status_code=404, detail="Company not found")
    return row


async def _project(session: AsyncSession, project_id: int) -> CrmProject:
    row = await session.scalar(select(CrmProject).where(CrmProject.id == project_id).options(*_project_load()))
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return row


async def _person(session: AsyncSession, person_id: int) -> CrmPerson:
    row = await session.scalar(select(CrmPerson).where(CrmPerson.id == person_id).options(*_person_load()))
    if row is None:
        raise HTTPException(status_code=404, detail="Person not found")
    return row


async def _page(session: AsyncSession, model, filters, stmt, page: int, page_size: int):
    total = int(await session.scalar(select(func.count()).select_from(model).where(*filters)) or 0)
    rows = (await session.scalars(stmt.offset((page - 1) * page_size).limit(page_size))).unique().all()
    return total, rows


async def list_lookups(session: AsyncSession, kind: str | None, include_inactive: bool) -> list[LookupOut]:
    if kind is not None and kind not in LOOKUP_KINDS:
        raise HTTPException(status_code=422, detail="Unknown lookup kind")
    stmt = select(CrmLookupValue).order_by(CrmLookupValue.sort_order, CrmLookupValue.name, CrmLookupValue.id)
    if kind:
        stmt = stmt.where(CrmLookupValue.kind == kind)
    if not include_inactive:
        stmt = stmt.where(CrmLookupValue.is_active.is_(True))
    rows = (await session.scalars(stmt)).all()
    return [LookupOut.model_validate(row) for row in rows]


async def create_lookup(session: AsyncSession, payload: LookupCreate) -> LookupOut:
    if payload.kind not in LOOKUP_KINDS:
        raise HTTPException(status_code=422, detail="Unknown lookup kind")
    name = _require(payload.name, "Name")
    slug = slugify(name)
    existing = await session.scalar(
        select(CrmLookupValue).where(CrmLookupValue.kind == payload.kind, CrmLookupValue.slug == slug)
    )
    if existing:
        raise HTTPException(status_code=409, detail="A value with this name already exists")
    row = CrmLookupValue(kind=payload.kind, name=name, slug=slug, is_active=True, sort_order=payload.sort_order)
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return LookupOut.model_validate(row)


async def update_lookup(session: AsyncSession, lookup_id: int, payload: LookupUpdate) -> LookupOut:
    row = await session.get(CrmLookupValue, lookup_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Lookup value not found")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data:
        name = _require(data["name"], "Name")
        slug = slugify(name)
        existing = await session.scalar(
            select(CrmLookupValue).where(
                CrmLookupValue.kind == row.kind,
                CrmLookupValue.slug == slug,
                CrmLookupValue.id != row.id,
            )
        )
        if existing:
            raise HTTPException(status_code=409, detail="A value with this name already exists")
        row.name = name
        row.slug = slug
    if "is_active" in data and data["is_active"] is not None:
        row.is_active = data["is_active"]
    if "sort_order" in data and data["sort_order"] is not None:
        row.sort_order = data["sort_order"]
    await session.flush()
    await session.refresh(row)
    return LookupOut.model_validate(row)


async def _apply_company(session: AsyncSession, company: CrmCompany, data: dict) -> None:
    if "name" in data:
        company.name = _limit(_require(data["name"], "Company name"), 512, "Company name") or ""
    if "website" in data:
        company.website = _checked(parse_http_url, data["website"])
    if "description" in data:
        company.description = clean_text(data["description"])
    if "business_activity" in data:
        company.business_activity = clean_text(data["business_activity"])
    if "company_type_id" in data:
        await _lookup_row(session, data["company_type_id"], "company_type", allow_inactive_id=company.company_type_id)
        company.company_type_id = data["company_type_id"]
    if "industry_id" in data:
        await _lookup_row(session, data["industry_id"], "industry", allow_inactive_id=company.industry_id)
        company.industry_id = data["industry_id"]
    if "country" in data:
        company.country = _limit(data["country"], 128, "Country")
    if "city" in data:
        company.city = _limit(data["city"], 128, "City")
    if "founded_year" in data:
        company.founded_year = _checked(parse_year, data["founded_year"])
    if "employee_count" in data:
        company.employee_count = _checked(parse_employee_count, data["employee_count"])
    if "employee_range" in data:
        company.employee_range = _limit(data["employee_range"], 64, "Employee range")
    if "linkedin_url" in data:
        company.linkedin_url = _checked(parse_http_url, data["linkedin_url"])
    if any(key in data for key in ("general_email", "additional_emails", "general_email_status")):
        if "general_email" in data:
            primary = data["general_email"]
            status_was_set = "general_email_status" in data
            status = data.get("general_email_status")
        else:
            primary = company.general_email
            status_was_set = True
            status = data["general_email_status"] if "general_email_status" in data else company.general_email_status
        additional = data["additional_emails"] if "additional_emails" in data else _load_email_entries(company.additional_emails_json)
        primary_email, verification, extras = _stored_emails(primary, additional, status=status, status_was_set=status_was_set)
        company.general_email = primary_email
        company.general_email_status = verification
        company.additional_emails_json = dump_json(extras)
    if "phone" in data:
        company.phone = _limit(data["phone"], 64, "Phone")
    if "notes" in data:
        company.notes = clean_text(data["notes"])
    if "source" in data:
        company.source = _limit(data["source"], 256, "Source")
    if "data_status" in data:
        company.data_status = _checked(parse_data_status, data["data_status"])
    if "identification_status" in data:
        company.identification_status = _checked(parse_identification_status, data["identification_status"])
    if "provenance" in data:
        company.provenance_json = dump_json(_checked(parse_provenance, data["provenance"])) if data["provenance"] else None
    if "sources" in data and data["sources"] is not None:
        company.sources_json = _sources_json(data["sources"])
    if "custom_fields" in data and data["custom_fields"] is not None:
        company.custom_fields_json = _custom_json(data["custom_fields"])


async def _apply_project(session: AsyncSession, project: CrmProject, data: dict) -> None:
    if "name" in data:
        project.name = _limit(_require(data["name"], "Project name"), 512, "Project name") or ""
    if "description" in data:
        project.description = clean_text(data["description"])
    if "project_type_id" in data:
        await _lookup_row(session, data["project_type_id"], "project_type", allow_inactive_id=project.project_type_id)
        project.project_type_id = data["project_type_id"]
    if "website" in data:
        project.website = _checked(parse_http_url, data["website"])
    if "industry_id" in data:
        await _lookup_row(session, data["industry_id"], "industry", allow_inactive_id=project.industry_id)
        project.industry_id = data["industry_id"]
    if "technologies" in data and data["technologies"] is not None:
        project.technologies_json = dump_json(_technologies(data["technologies"]))
    if "status_id" in data:
        await _lookup_row(session, data["status_id"], "project_status", allow_inactive_id=project.status_id)
        project.status_id = data["status_id"]
    if "launch_date" in data:
        value = data["launch_date"]
        project.launch_date = value if isinstance(value, date) or value is None else _checked(parse_iso_date, value)
    if "linkedin_url" in data:
        project.linkedin_url = _checked(parse_http_url, data["linkedin_url"])
    if "notes" in data:
        project.notes = clean_text(data["notes"])
    if "source" in data:
        project.source = _limit(data["source"], 256, "Source")
    if "data_status" in data:
        project.data_status = _checked(parse_data_status, data["data_status"])
    if "identification_status" in data:
        project.identification_status = _checked(parse_identification_status, data["identification_status"])
    if "provenance" in data:
        project.provenance_json = dump_json(_checked(parse_provenance, data["provenance"])) if data["provenance"] else None
    if "sources" in data and data["sources"] is not None:
        project.sources_json = _sources_json(data["sources"])
    if "custom_fields" in data and data["custom_fields"] is not None:
        project.custom_fields_json = _custom_json(data["custom_fields"])


async def _apply_person(person: CrmPerson, data: dict) -> None:
    if any(key in data for key in ("first_name", "last_name", "full_name")):
        first = data["first_name"] if "first_name" in data else person.first_name
        last = data["last_name"] if "last_name" in data else person.last_name
        full = data["full_name"] if "full_name" in data else None
        person.first_name = _limit(first, 128, "First name")
        person.last_name = _limit(last, 128, "Last name")
        person.full_name = _full_name(person.first_name, person.last_name, full)
    if "description" in data:
        person.description = clean_text(data["description"])
    if "job_title" in data:
        person.job_title = _limit(data["job_title"], 256, "Job title")
    if "responsibilities" in data:
        person.responsibilities = clean_text(data["responsibilities"])
    if "linkedin_url" in data:
        person.linkedin_url = _checked(parse_http_url, data["linkedin_url"])
    if any(key in data for key in ("primary_email", "additional_emails", "primary_email_status")):
        if "primary_email" in data:
            primary = data["primary_email"]
            status_was_set = "primary_email_status" in data
            status = data.get("primary_email_status")
        else:
            primary = person.primary_email
            status_was_set = True
            status = data["primary_email_status"] if "primary_email_status" in data else person.primary_email_status
        additional = data["additional_emails"] if "additional_emails" in data else _load_email_entries(person.additional_emails_json)
        primary_email, verification, extras = _stored_emails(primary, additional, status=status, status_was_set=status_was_set)
        person.primary_email = primary_email
        person.primary_email_status = verification
        person.additional_emails_json = dump_json(extras)
    if "phone" in data:
        person.phone = _limit(data["phone"], 64, "Phone")
    if "country" in data:
        person.country = _limit(data["country"], 128, "Country")
    if "city" in data:
        person.city = _limit(data["city"], 128, "City")
    if "notes" in data:
        person.notes = clean_text(data["notes"])
    if "source" in data:
        person.source = _limit(data["source"], 256, "Source")
    if "data_status" in data:
        person.data_status = _checked(parse_data_status, data["data_status"])
    if "provenance" in data:
        person.provenance_json = dump_json(_checked(parse_provenance, data["provenance"])) if data["provenance"] else None
    if "sources" in data and data["sources"] is not None:
        person.sources_json = _sources_json(data["sources"])
    if "custom_fields" in data and data["custom_fields"] is not None:
        person.custom_fields_json = _custom_json(data["custom_fields"])


_SOURCE_FIELDS = {"source", "provenance", "sources", "custom_fields"}


async def _stamp_source_tags(session: AsyncSession, kind: str, entity_id: int) -> None:
    from app.services.crm_tags import apply_record_source_tags

    await session.run_sync(lambda sync: apply_record_source_tags(sync, kind, entity_id))


async def create_company(session: AsyncSession, payload: CompanyWrite) -> CompanyDetail:
    company = CrmCompany(name="pending", data_status="unconfirmed", identification_status="anonymous", general_email_status="not_found")
    await _apply_company(session, company, payload.model_dump())
    session.add(company)
    await session.flush()
    await _stamp_source_tags(session, "company", company.id)
    return company_detail(await _company(session, company.id))


async def update_company(session: AsyncSession, company_id: int, payload: CompanyUpdate) -> CompanyDetail:
    company = await _company(session, company_id)
    data = payload.model_dump(exclude_unset=True)
    await _apply_company(session, company, data)
    await session.flush()
    if _SOURCE_FIELDS & data.keys():
        await _stamp_source_tags(session, "company", company.id)
    return company_detail(await _company(session, company_id))


async def get_company(session: AsyncSession, company_id: int) -> CompanyDetail:
    return company_detail(await _company(session, company_id))


async def delete_company(session: AsyncSession, company_id: int) -> None:
    company = await session.get(CrmCompany, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    await session.delete(company)


async def list_companies(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    country: str | None,
    industry_id: int | None,
    company_type_id: int | None,
    identification_status: str | None = None,
    tag_ids: list[int] | None = None,
    tag_match: str = "any",
    sort: str,
    direction: str,
) -> PageCompanies:
    column = _sort_column(sort, COMPANY_SORTS, "name")
    way = _direction(direction)
    filters = []
    if search:
        filters.append(_contains(CrmCompany.name, search))
    if country:
        filters.append(func.lower(CrmCompany.country) == country.strip().casefold())
    if industry_id is not None:
        filters.append(CrmCompany.industry_id == industry_id)
    if company_type_id is not None:
        filters.append(CrmCompany.company_type_id == company_type_id)
    if identification_status:
        filters.append(CrmCompany.identification_status == _checked(parse_identification_status, identification_status))
    from app.services.crm_tags import entity_tag_clause

    tag_clause = entity_tag_clause(CrmCompany.id, CrmCompanyTag, CrmCompanyTag.company_id, tag_ids or [], tag_match)
    if tag_clause is not None:
        filters.append(tag_clause)
    order = column.asc() if way == "asc" else column.desc()
    stmt = (
        select(CrmCompany)
        .where(*filters)
        .options(selectinload(CrmCompany.company_type), selectinload(CrmCompany.industry), selectinload(CrmCompany.tag_links).selectinload(CrmCompanyTag.tag))
        .order_by(order, CrmCompany.id.asc())
    )
    total, rows = await _page(session, CrmCompany, filters, stmt, page, page_size)
    return PageCompanies(items=[company_list_item(row) for row in rows], total=total, page=page, page_size=page_size)


async def create_project(session: AsyncSession, payload: ProjectWrite) -> ProjectDetail:
    project = CrmProject(name="pending", data_status="unconfirmed", identification_status="anonymous")
    await _apply_project(session, project, payload.model_dump())
    session.add(project)
    await session.flush()
    await _stamp_source_tags(session, "project", project.id)
    return project_detail(await _project(session, project.id))


async def update_project(session: AsyncSession, project_id: int, payload: ProjectUpdate) -> ProjectDetail:
    project = await _project(session, project_id)
    data = payload.model_dump(exclude_unset=True)
    await _apply_project(session, project, data)
    await session.flush()
    if _SOURCE_FIELDS & data.keys():
        await _stamp_source_tags(session, "project", project.id)
    return project_detail(await _project(session, project_id))


async def get_project(session: AsyncSession, project_id: int) -> ProjectDetail:
    return project_detail(await _project(session, project_id))


async def delete_project(session: AsyncSession, project_id: int) -> None:
    project = await session.get(CrmProject, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    await session.delete(project)


async def list_projects(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    project_type_id: int | None,
    industry_id: int | None,
    status_id: int | None,
    company_id: int | None,
    identification_status: str | None = None,
    tag_ids: list[int] | None = None,
    tag_match: str = "any",
    sort: str,
    direction: str,
) -> PageProjects:
    column = _sort_column(sort, PROJECT_SORTS, "name")
    way = _direction(direction)
    filters = []
    if search:
        filters.append(or_(_contains(CrmProject.name, search), _contains(CrmProject.description, search)))
    if project_type_id is not None:
        filters.append(CrmProject.project_type_id == project_type_id)
    if industry_id is not None:
        filters.append(CrmProject.industry_id == industry_id)
    if status_id is not None:
        filters.append(CrmProject.status_id == status_id)
    if company_id is not None:
        filters.append(
            select(CrmCompanyProject.id)
            .where(CrmCompanyProject.project_id == CrmProject.id, CrmCompanyProject.company_id == company_id)
            .exists()
        )
    if identification_status:
        filters.append(CrmProject.identification_status == _checked(parse_identification_status, identification_status))
    from app.services.crm_tags import entity_tag_clause

    tag_clause = entity_tag_clause(CrmProject.id, CrmProjectTag, CrmProjectTag.project_id, tag_ids or [], tag_match)
    if tag_clause is not None:
        filters.append(tag_clause)
    order = column.asc() if way == "asc" else column.desc()
    stmt = select(CrmProject).where(*filters).options(*_project_load()).order_by(order, CrmProject.id.asc())
    total, rows = await _page(session, CrmProject, filters, stmt, page, page_size)
    return PageProjects(items=[project_list_item(row) for row in rows], total=total, page=page, page_size=page_size)


async def create_person(session: AsyncSession, payload: PersonWrite) -> PersonDetail:
    person = CrmPerson(full_name="pending", data_status="unconfirmed", primary_email_status="not_found")
    await _apply_person(person, payload.model_dump())
    session.add(person)
    await session.flush()
    await _stamp_source_tags(session, "person", person.id)
    return person_detail(await _person(session, person.id))


async def update_person(session: AsyncSession, person_id: int, payload: PersonUpdate) -> PersonDetail:
    person = await _person(session, person_id)
    data = payload.model_dump(exclude_unset=True)
    await _apply_person(person, data)
    await session.flush()
    if _SOURCE_FIELDS & data.keys():
        await _stamp_source_tags(session, "person", person.id)
    return person_detail(await _person(session, person_id))


async def get_person(session: AsyncSession, person_id: int) -> PersonDetail:
    return person_detail(await _person(session, person_id))


async def delete_person(session: AsyncSession, person_id: int) -> None:
    person = await session.get(CrmPerson, person_id)
    if person is None:
        raise HTTPException(status_code=404, detail="Person not found")
    await session.delete(person)


async def list_people(
    session: AsyncSession,
    *,
    page: int,
    page_size: int,
    search: str | None,
    country: str | None,
    job_title: str | None,
    company_id: int | None,
    tag_ids: list[int] | None = None,
    tag_match: str = "any",
    sort: str,
    direction: str,
) -> PagePeople:
    column = _sort_column(sort, PEOPLE_SORTS, "full_name")
    way = _direction(direction)
    filters = []
    if search:
        filters.append(
            or_(
                _contains(CrmPerson.full_name, search),
                _contains(CrmPerson.first_name, search),
                _contains(CrmPerson.last_name, search),
                _contains(CrmPerson.job_title, search),
                _contains(CrmPerson.primary_email, search),
                _contains(CrmPerson.linkedin_url, search),
                _contains(CrmPerson.additional_emails_json, search),
            )
        )
    if country:
        filters.append(func.lower(CrmPerson.country) == country.strip().casefold())
    if job_title:
        title_links = select(CrmCompanyPerson.person_id).where(_contains(CrmCompanyPerson.job_title, job_title))
        filters.append(or_(_contains(CrmPerson.job_title, job_title), CrmPerson.id.in_(title_links)))
    if company_id is not None:
        filters.append(
            select(CrmCompanyPerson.id)
            .where(CrmCompanyPerson.person_id == CrmPerson.id, CrmCompanyPerson.company_id == company_id)
            .exists()
        )
    from app.services.crm_tags import entity_tag_clause

    tag_clause = entity_tag_clause(CrmPerson.id, CrmPersonTag, CrmPersonTag.person_id, tag_ids or [], tag_match)
    if tag_clause is not None:
        filters.append(tag_clause)
    order = column.asc() if way == "asc" else column.desc()
    stmt = select(CrmPerson).where(*filters).options(*_person_load()).order_by(order, CrmPerson.id.asc())
    total, rows = await _page(session, CrmPerson, filters, stmt, page, page_size)
    return PagePeople(items=[person_list_item(row) for row in rows], total=total, page=page, page_size=page_size)


async def _unique(session: AsyncSession, model, key: str, current_id: int | None = None) -> None:
    existing = await session.scalar(select(model).where(model.dedupe_key == key))
    if existing is not None and existing.id != current_id:
        raise HTTPException(status_code=409, detail="This relationship already exists")


async def link_company_person(
    session: AsyncSession,
    *,
    company_id: int | None,
    person_id: int | None,
    company: CompanyWrite | None,
    person: PersonWrite | None,
    job_title: str | None,
    department: str | None,
    relationship_type: str | None,
    is_current: bool,
    start_date: date | None,
    end_date: date | None,
    notes: str | None,
) -> CompanyPersonLinkOut:
    if company_id is None:
        if company is None:
            raise HTTPException(status_code=422, detail="Company is required")
        created = await create_company(session, company)
        company_id = created.id
    if person_id is None:
        if person is None:
            raise HTTPException(status_code=422, detail="Person is required")
        created_person = await create_person(session, person)
        person_id = created_person.id
    company_row = await session.get(CrmCompany, company_id)
    person_row = await session.get(CrmPerson, person_id)
    if company_row is None:
        raise HTTPException(status_code=404, detail="Company not found")
    if person_row is None:
        raise HTTPException(status_code=404, detail="Person not found")
    title = _limit(job_title, 256, "Job title")
    dept = _limit(department, 128, "Department")
    rel = _limit(relationship_type, 128, "Relationship type")
    _dates(start_date, end_date)
    key = dedupe_key(company_id, person_id, title, dept, rel)
    await _unique(session, CrmCompanyPerson, key)
    link = CrmCompanyPerson(
        company_id=company_id,
        person_id=person_id,
        job_title=title,
        department=dept,
        relationship_type=rel,
        is_current=is_current,
        start_date=start_date,
        end_date=end_date,
        notes=clean_text(notes),
        dedupe_key=key,
    )
    session.add(link)
    await session.flush()
    return company_person_out(link, company=company_row, person=person_row)


async def update_company_person(
    session: AsyncSession, link_id: int, payload: CompanyPersonLinkUpdate, *, company_id: int | None = None, person_id: int | None = None
) -> CompanyPersonLinkOut:
    link = await session.get(CrmCompanyPerson, link_id)
    if link is None or (company_id is not None and link.company_id != company_id) or (person_id is not None and link.person_id != person_id):
        raise HTTPException(status_code=404, detail="Relationship not found")
    data = payload.model_dump(exclude_unset=True)
    title = _limit(data["job_title"], 256, "Job title") if "job_title" in data else link.job_title
    dept = _limit(data["department"], 128, "Department") if "department" in data else link.department
    rel = _limit(data["relationship_type"], 128, "Relationship type") if "relationship_type" in data else link.relationship_type
    start = data["start_date"] if "start_date" in data else link.start_date
    end = data["end_date"] if "end_date" in data else link.end_date
    _dates(start, end)
    key = dedupe_key(link.company_id, link.person_id, title, dept, rel)
    await _unique(session, CrmCompanyPerson, key, link.id)
    link.job_title = title
    link.department = dept
    link.relationship_type = rel
    link.start_date = start
    link.end_date = end
    if "is_current" in data and data["is_current"] is not None:
        link.is_current = data["is_current"]
    if "notes" in data:
        link.notes = clean_text(data["notes"])
    link.dedupe_key = key
    await session.flush()
    company_row = await session.get(CrmCompany, link.company_id)
    person_row = await session.get(CrmPerson, link.person_id)
    assert company_row and person_row
    return company_person_out(link, company=company_row, person=person_row)


async def delete_company_person(session: AsyncSession, link_id: int, *, company_id: int | None = None, person_id: int | None = None) -> None:
    link = await session.get(CrmCompanyPerson, link_id)
    if link is None or (company_id is not None and link.company_id != company_id) or (person_id is not None and link.person_id != person_id):
        raise HTTPException(status_code=404, detail="Relationship not found")
    await session.delete(link)


async def link_company_project(
    session: AsyncSession,
    *,
    company_id: int | None,
    project_id: int | None,
    company: CompanyWrite | None,
    project: ProjectWrite | None,
    relationship_type: str | None,
    notes: str | None,
) -> CompanyProjectLinkOut:
    if company_id is None:
        if company is None:
            raise HTTPException(status_code=422, detail="Company is required")
        company_id = (await create_company(session, company)).id
    if project_id is None:
        if project is None:
            raise HTTPException(status_code=422, detail="Project is required")
        project_id = (await create_project(session, project)).id
    company_row = await session.get(CrmCompany, company_id)
    project_row = await session.get(CrmProject, project_id)
    if company_row is None:
        raise HTTPException(status_code=404, detail="Company not found")
    if project_row is None:
        raise HTTPException(status_code=404, detail="Project not found")
    rel = _limit(relationship_type, 128, "Relationship type")
    key = dedupe_key(company_id, project_id, rel)
    await _unique(session, CrmCompanyProject, key)
    link = CrmCompanyProject(
        company_id=company_id,
        project_id=project_id,
        relationship_type=rel,
        notes=clean_text(notes),
        dedupe_key=key,
    )
    session.add(link)
    await session.flush()
    return company_project_out(link, company=company_row, project=project_row)


async def update_company_project(
    session: AsyncSession, link_id: int, payload: CompanyProjectLinkUpdate, *, company_id: int | None = None, project_id: int | None = None
) -> CompanyProjectLinkOut:
    link = await session.get(CrmCompanyProject, link_id)
    if link is None or (company_id is not None and link.company_id != company_id) or (project_id is not None and link.project_id != project_id):
        raise HTTPException(status_code=404, detail="Relationship not found")
    data = payload.model_dump(exclude_unset=True)
    rel = _limit(data["relationship_type"], 128, "Relationship type") if "relationship_type" in data else link.relationship_type
    key = dedupe_key(link.company_id, link.project_id, rel)
    await _unique(session, CrmCompanyProject, key, link.id)
    link.relationship_type = rel
    link.dedupe_key = key
    if "notes" in data:
        link.notes = clean_text(data["notes"])
    await session.flush()
    company_row = await session.get(CrmCompany, link.company_id)
    project_row = await session.get(CrmProject, link.project_id)
    assert company_row and project_row
    return company_project_out(link, company=company_row, project=project_row)


async def delete_company_project(session: AsyncSession, link_id: int, *, company_id: int | None = None, project_id: int | None = None) -> None:
    link = await session.get(CrmCompanyProject, link_id)
    if link is None or (company_id is not None and link.company_id != company_id) or (project_id is not None and link.project_id != project_id):
        raise HTTPException(status_code=404, detail="Relationship not found")
    await session.delete(link)


async def link_project_person(
    session: AsyncSession,
    *,
    project_id: int | None,
    person_id: int | None,
    project: ProjectWrite | None,
    person: PersonWrite | None,
    role: str | None,
    notes: str | None,
) -> ProjectPersonLinkOut:
    if project_id is None:
        if project is None:
            raise HTTPException(status_code=422, detail="Project is required")
        project_id = (await create_project(session, project)).id
    if person_id is None:
        if person is None:
            raise HTTPException(status_code=422, detail="Person is required")
        person_id = (await create_person(session, person)).id
    project_row = await session.get(CrmProject, project_id)
    person_row = await session.get(CrmPerson, person_id)
    if project_row is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if person_row is None:
        raise HTTPException(status_code=404, detail="Person not found")
    role_text = _limit(role, 256, "Role")
    key = dedupe_key(project_id, person_id, role_text)
    await _unique(session, CrmProjectPerson, key)
    link = CrmProjectPerson(
        project_id=project_id,
        person_id=person_id,
        role=role_text,
        notes=clean_text(notes),
        dedupe_key=key,
    )
    session.add(link)
    await session.flush()
    return project_person_out(link, project=project_row, person=person_row)


async def update_project_person(
    session: AsyncSession, link_id: int, payload: ProjectPersonLinkUpdate, *, project_id: int | None = None, person_id: int | None = None
) -> ProjectPersonLinkOut:
    link = await session.get(CrmProjectPerson, link_id)
    if link is None or (project_id is not None and link.project_id != project_id) or (person_id is not None and link.person_id != person_id):
        raise HTTPException(status_code=404, detail="Relationship not found")
    data = payload.model_dump(exclude_unset=True)
    role = _limit(data["role"], 256, "Role") if "role" in data else link.role
    key = dedupe_key(link.project_id, link.person_id, role)
    await _unique(session, CrmProjectPerson, key, link.id)
    link.role = role
    link.dedupe_key = key
    if "notes" in data:
        link.notes = clean_text(data["notes"])
    await session.flush()
    project_row = await session.get(CrmProject, link.project_id)
    person_row = await session.get(CrmPerson, link.person_id)
    assert project_row and person_row
    return project_person_out(link, project=project_row, person=person_row)


async def delete_project_person(session: AsyncSession, link_id: int, *, project_id: int | None = None, person_id: int | None = None) -> None:
    link = await session.get(CrmProjectPerson, link_id)
    if link is None or (project_id is not None and link.project_id != project_id) or (person_id is not None and link.person_id != person_id):
        raise HTTPException(status_code=404, detail="Relationship not found")
    await session.delete(link)


def _csv(filename: str, headers: list[str], rows: list[list[object]]) -> PlainTextResponse:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    return PlainTextResponse(
        "\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _joined(values: list[str] | None) -> str:
    return "; ".join(values or [])


def _email_cell(entries) -> str:
    parts = []
    for item in entries or []:
        email = item.email if hasattr(item, "email") else item["email"]
        status = item.status if hasattr(item, "status") else item.get("status") or "unknown"
        parts.append(email if status == "unknown" else f"{email}|{status}")
    return "; ".join(parts)


def _csv_email_entries(value: object | None) -> list[dict]:
    entries = []
    for part in split_multi(value):
        if "|" in part:
            email, status = part.split("|", 1)
            entries.append({"email": email.strip(), "status": status.strip()})
        else:
            entries.append({"email": part, "status": "unknown"})
    return entries


def _source_cell(sources: list[SourceLink]) -> str:
    parts = []
    for source in sources:
        parts.append(source.label if not source.url else f"{source.label}|{source.url}")
    return "; ".join(parts)


COMPANY_HEADERS = [
    "name",
    "website",
    "description",
    "business_activity",
    "company_type",
    "industry",
    "country",
    "city",
    "founded_year",
    "employee_count",
    "employee_range",
    "linkedin_url",
    "general_email",
    "general_email_status",
    "additional_emails",
    "phone",
    "notes",
    "source",
    "data_status",
    "identification_status",
    "sources",
]


async def export_companies_csv(session: AsyncSession, **filters) -> PlainTextResponse:
    page = await list_companies(session, page=1, page_size=10000, **filters)
    detailed = []
    for item in page.items:
        detailed.append(await get_company(session, item.id))
    rows = []
    for company in detailed:
        rows.append(
            [
                company.name,
                company.website,
                company.description,
                company.business_activity,
                company.company_type.name if company.company_type else "",
                company.industry.name if company.industry else "",
                company.country,
                company.city,
                company.founded_year,
                company.employee_count,
                company.employee_range,
                company.linkedin_url,
                company.general_email,
                company.general_email_status,
                _email_cell(company.additional_emails),
                company.phone,
                company.notes,
                company.source,
                company.data_status,
                company.identification_status,
                _source_cell(company.sources),
            ]
        )
    return _csv("companies.csv", COMPANY_HEADERS, rows)


PROJECT_HEADERS = [
    "name",
    "description",
    "project_type",
    "website",
    "industry",
    "technologies",
    "status",
    "launch_date",
    "linkedin_url",
    "notes",
    "source",
    "data_status",
    "identification_status",
    "sources",
]


async def export_projects_csv(session: AsyncSession, **filters) -> PlainTextResponse:
    page = await list_projects(session, page=1, page_size=10000, **filters)
    rows = []
    for item in page.items:
        project = await get_project(session, item.id)
        rows.append(
            [
                project.name,
                project.description,
                project.project_type.name if project.project_type else "",
                project.website,
                project.industry.name if project.industry else "",
                _joined(project.technologies),
                project.status.name if project.status else "",
                project.launch_date.isoformat() if project.launch_date else "",
                project.linkedin_url,
                project.notes,
                project.source,
                project.data_status,
                project.identification_status,
                _source_cell(project.sources),
            ]
        )
    return _csv("projects.csv", PROJECT_HEADERS, rows)


PEOPLE_HEADERS = [
    "first_name",
    "last_name",
    "full_name",
    "description",
    "job_title",
    "responsibilities",
    "linkedin_url",
    "primary_email",
    "primary_email_status",
    "additional_emails",
    "phone",
    "country",
    "city",
    "notes",
    "source",
    "data_status",
    "sources",
]


async def export_people_csv(session: AsyncSession, **filters) -> PlainTextResponse:
    page = await list_people(session, page=1, page_size=10000, **filters)
    rows = []
    for item in page.items:
        person = await get_person(session, item.id)
        rows.append(
            [
                person.first_name,
                person.last_name,
                person.full_name,
                person.description,
                person.job_title,
                person.responsibilities,
                person.linkedin_url,
                person.primary_email,
                person.primary_email_status,
                _email_cell(person.additional_emails),
                person.phone,
                person.country,
                person.city,
                person.notes,
                person.source,
                person.data_status,
                _source_cell(person.sources),
            ]
        )
    return _csv("people.csv", PEOPLE_HEADERS, rows)


def _reader(content: bytes) -> csv.DictReader:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames:
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
    return reader


def _sources_cell(value: object | None) -> list[dict]:
    items = []
    for part in split_multi(value):
        if "|" in part:
            label, url = part.split("|", 1)
        else:
            label, url = part, None
        items.append({"label": label.strip(), "url": clean_text(url)})
    return items


async def import_companies_csv(session: AsyncSession, content: bytes) -> ImportResult:
    reader = _reader(content)
    if not reader.fieldnames or "name" not in reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV must include a name column")
    created = 0
    errors: list[ImportRowError] = []
    for index, row in enumerate(reader, start=2):
        if not clean_text(row.get("name")):
            errors.append(ImportRowError(row=index, message="Name is required"))
            continue
        try:
            async with session.begin_nested():
                payload = CompanyWrite(
                    name=row.get("name") or "",
                    website=clean_text(row.get("website")),
                    description=clean_text(row.get("description")),
                    business_activity=clean_text(row.get("business_activity")),
                    company_type_id=await lookup_id_by_name(session, "company_type", row.get("company_type")),
                    industry_id=await lookup_id_by_name(session, "industry", row.get("industry")),
                    country=clean_text(row.get("country")),
                    city=clean_text(row.get("city")),
                    founded_year=_checked(parse_year, row.get("founded_year")),
                    employee_count=_checked(parse_employee_count, row.get("employee_count")),
                    employee_range=clean_text(row.get("employee_range")),
                    linkedin_url=clean_text(row.get("linkedin_url")),
                    general_email=clean_text(row.get("general_email")),
                    general_email_status=clean_text(row.get("general_email_status")),
                    additional_emails=_csv_email_entries(row.get("additional_emails")),
                    phone=clean_text(row.get("phone")),
                    notes=clean_text(row.get("notes")),
                    source=clean_text(row.get("source")),
                    data_status=_checked(parse_data_status, row.get("data_status")) if clean_text(row.get("data_status")) else "unconfirmed",
                    identification_status=_checked(parse_identification_status, row.get("identification_status")) if clean_text(row.get("identification_status")) else "anonymous",
                    sources=[SourceLink(**item) for item in _sources_cell(row.get("sources"))],
                )
                await create_company(session, payload)
            created += 1
        except HTTPException as exc:
            message = exc.detail if isinstance(exc.detail, str) else "Invalid row"
            errors.append(ImportRowError(row=index, message=message))
        except ValidationError as exc:
            errors.append(ImportRowError(row=index, message=exc.errors()[0]["msg"]))
    return ImportResult(created=created, skipped=len(errors), errors=errors)


async def import_projects_csv(session: AsyncSession, content: bytes) -> ImportResult:
    reader = _reader(content)
    if not reader.fieldnames or "name" not in reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV must include a name column")
    created = 0
    errors: list[ImportRowError] = []
    for index, row in enumerate(reader, start=2):
        if not clean_text(row.get("name")):
            errors.append(ImportRowError(row=index, message="Name is required"))
            continue
        try:
            async with session.begin_nested():
                launch = clean_text(row.get("launch_date"))
                payload = ProjectWrite(
                    name=row.get("name") or "",
                    description=clean_text(row.get("description")),
                    project_type_id=await lookup_id_by_name(session, "project_type", row.get("project_type")),
                    website=clean_text(row.get("website")),
                    industry_id=await lookup_id_by_name(session, "industry", row.get("industry")),
                    technologies=split_multi(row.get("technologies")),
                    status_id=await lookup_id_by_name(session, "project_status", row.get("status")),
                    launch_date=_checked(parse_iso_date, launch) if launch else None,
                    linkedin_url=clean_text(row.get("linkedin_url")),
                    notes=clean_text(row.get("notes")),
                    source=clean_text(row.get("source")),
                    data_status=_checked(parse_data_status, row.get("data_status")) if clean_text(row.get("data_status")) else "unconfirmed",
                    identification_status=_checked(parse_identification_status, row.get("identification_status")) if clean_text(row.get("identification_status")) else "anonymous",
                    sources=[SourceLink(**item) for item in _sources_cell(row.get("sources"))],
                )
                await create_project(session, payload)
            created += 1
        except HTTPException as exc:
            message = exc.detail if isinstance(exc.detail, str) else "Invalid row"
            errors.append(ImportRowError(row=index, message=message))
        except ValidationError as exc:
            errors.append(ImportRowError(row=index, message=exc.errors()[0]["msg"]))
    return ImportResult(created=created, skipped=len(errors), errors=errors)


async def import_people_csv(session: AsyncSession, content: bytes) -> ImportResult:
    reader = _reader(content)
    if not reader.fieldnames or not ({"full_name", "first_name", "last_name"} & set(reader.fieldnames)):
        raise HTTPException(status_code=400, detail="CSV must include a name column")
    created = 0
    errors: list[ImportRowError] = []
    for index, row in enumerate(reader, start=2):
        if not any(clean_text(row.get(key)) for key in ("full_name", "first_name", "last_name")):
            errors.append(ImportRowError(row=index, message="A name is required"))
            continue
        try:
            async with session.begin_nested():
                payload = PersonWrite(
                    first_name=clean_text(row.get("first_name")),
                    last_name=clean_text(row.get("last_name")),
                    full_name=clean_text(row.get("full_name")),
                    description=clean_text(row.get("description")),
                    job_title=clean_text(row.get("job_title")),
                    responsibilities=clean_text(row.get("responsibilities")),
                    linkedin_url=clean_text(row.get("linkedin_url")),
                    primary_email=clean_text(row.get("primary_email")),
                    primary_email_status=clean_text(row.get("primary_email_status")),
                    additional_emails=_csv_email_entries(row.get("additional_emails")),
                    phone=clean_text(row.get("phone")),
                    country=clean_text(row.get("country")),
                    city=clean_text(row.get("city")),
                    notes=clean_text(row.get("notes")),
                    source=clean_text(row.get("source")),
                    data_status=_checked(parse_data_status, row.get("data_status")) if clean_text(row.get("data_status")) else "unconfirmed",
                    sources=[SourceLink(**item) for item in _sources_cell(row.get("sources"))],
                )
                await create_person(session, payload)
            created += 1
        except HTTPException as exc:
            message = exc.detail if isinstance(exc.detail, str) else "Invalid row"
            errors.append(ImportRowError(row=index, message=message))
        except ValidationError as exc:
            errors.append(ImportRowError(row=index, message=exc.errors()[0]["msg"]))
    return ImportResult(created=created, skipped=len(errors), errors=errors)


async def dashboard(session: AsyncSession) -> CrmDashboard:
    async def count(model, status: str | None = None) -> int:
        stmt = select(func.count()).select_from(model)
        if status:
            stmt = stmt.where(model.data_status == status)
        return int(await session.scalar(stmt) or 0)

    async def recent(model, label):
        rows = (await session.scalars(select(model).order_by(model.created_at.desc(), model.id.desc()).limit(5))).all()
        return [RecentRecord(id=row.id, name=label(row), data_status=row.data_status, created_at=row.created_at) for row in rows]

    confirmed = await count(CrmCompany, "confirmed") + await count(CrmProject, "confirmed") + await count(CrmPerson, "confirmed")
    unconfirmed = await count(CrmCompany, "unconfirmed") + await count(CrmProject, "unconfirmed") + await count(CrmPerson, "unconfirmed")
    return CrmDashboard(
        companies=await count(CrmCompany),
        projects=await count(CrmProject),
        people=await count(CrmPerson),
        confirmed=confirmed,
        unconfirmed=unconfirmed,
        recent_companies=await recent(CrmCompany, lambda row: row.name),
        recent_projects=await recent(CrmProject, lambda row: row.name),
        recent_people=await recent(CrmPerson, lambda row: row.full_name),
    )


async def facets(session: AsyncSession) -> CrmFacets:
    company_countries = (await session.scalars(select(CrmCompany.country).where(CrmCompany.country.is_not(None)))).all()
    person_countries = (await session.scalars(select(CrmPerson.country).where(CrmPerson.country.is_not(None)))).all()
    titles = (await session.scalars(select(CrmPerson.job_title).where(CrmPerson.job_title.is_not(None)))).all()
    link_titles = (await session.scalars(select(CrmCompanyPerson.job_title).where(CrmCompanyPerson.job_title.is_not(None)))).all()
    countries = sorted({value.strip() for value in [*company_countries, *person_countries] if value and value.strip()}, key=str.casefold)
    job_titles = sorted({value.strip() for value in [*titles, *link_titles] if value and value.strip()}, key=str.casefold)
    return CrmFacets(countries=countries, job_titles=job_titles)


def link_from_company_person(company_id: int, payload: CompanyPersonLinkCreate):
    return dict(
        company_id=company_id,
        person_id=payload.person_id,
        company=None,
        person=payload.person,
        job_title=payload.job_title,
        department=payload.department,
        relationship_type=payload.relationship_type,
        is_current=payload.is_current,
        start_date=payload.start_date,
        end_date=payload.end_date,
        notes=payload.notes,
    )


def link_from_person_company(person_id: int, payload) -> dict:
    return dict(
        company_id=payload.company_id,
        person_id=person_id,
        company=payload.company,
        person=None,
        job_title=payload.job_title,
        department=payload.department,
        relationship_type=payload.relationship_type,
        is_current=payload.is_current,
        start_date=payload.start_date,
        end_date=payload.end_date,
        notes=payload.notes,
    )


def link_from_company_project(company_id: int, payload: CompanyProjectLinkCreate) -> dict:
    return dict(
        company_id=company_id,
        project_id=payload.project_id,
        company=None,
        project=payload.project,
        relationship_type=payload.relationship_type,
        notes=payload.notes,
    )


def link_from_project_company(project_id: int, payload: ProjectCompanyLinkCreate) -> dict:
    return dict(
        company_id=payload.company_id,
        project_id=project_id,
        company=payload.company,
        project=None,
        relationship_type=payload.relationship_type,
        notes=payload.notes,
    )


def link_from_project_person(project_id: int, payload: ProjectPersonLinkCreate) -> dict:
    return dict(
        project_id=project_id,
        person_id=payload.person_id,
        project=None,
        person=payload.person,
        role=payload.role,
        notes=payload.notes,
    )


def link_from_person_project(person_id: int, payload: PersonProjectLinkCreate) -> dict:
    return dict(
        project_id=payload.project_id,
        person_id=person_id,
        project=payload.project,
        person=None,
        role=payload.role,
        notes=payload.notes,
    )

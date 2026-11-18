import csv
import io
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.domain import normalize_domain
from app.core.enums import LeadStatus
from app.models import Company, Contact
from app.schemas.crm import CompanyCreate, CompanyOut, CompanyUpdate, PaginatedCompanies
from app.services.companies import find_duplicate_company, get_or_create_tags, load_company


def company_to_out(company: Company) -> CompanyOut:
    return CompanyOut.model_validate(company)


async def list_companies(
    session: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 25,
    search: str | None = None,
    country: str | None = None,
    industry: str | None = None,
    lead_status: str | None = None,
    enrichment_status: str | None = None,
    has_decision_maker: bool | None = None,
    has_verified_email: bool | None = None,
    has_linkedin: bool | None = None,
    has_phone: bool | None = None,
) -> PaginatedCompanies:
    q = select(Company).options(selectinload(Company.tags))
    count_q = select(func.count(Company.id))

    filters = []
    if search:
        like = f"%{search}%"
        filters.append(
            or_(
                Company.name.ilike(like),
                Company.website.ilike(like),
                Company.normalized_domain.ilike(like),
            )
        )
    if country:
        filters.append(Company.country == country)
    if industry:
        filters.append(Company.industry == industry)
    if lead_status:
        filters.append(Company.lead_status == lead_status)
    if enrichment_status:
        filters.append(Company.enrichment_status == enrichment_status)
    if has_decision_maker is True:
        dm_sub = select(Contact.company_id).where(
            Contact.company_id.isnot(None),
            Contact.normalized_role.isnot(None),
            Contact.normalized_role != "other",
        )
        filters.append(Company.id.in_(dm_sub))
    if has_verified_email is True:
        filters.append(
            Company.id.in_(
                select(Contact.company_id).where(
                    Contact.email.isnot(None),
                    Contact.email_status.in_(("verified", "valid")),
                )
            )
        )
    if has_linkedin is True:
        filters.append(
            Company.id.in_(select(Contact.company_id).where(Contact.linkedin_url.isnot(None)))
        )
    if has_phone is True:
        filters.append(
            Company.id.in_(select(Contact.company_id).where(Contact.phone.isnot(None)))
        )

    for f in filters:
        q = q.where(f)
        count_q = count_q.where(f)

    total = (await session.execute(count_q)).scalar_one()
    q = q.order_by(Company.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(q)).scalars().all()
    return PaginatedCompanies(
        items=[company_to_out(c) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


async def create_company(session: AsyncSession, data: CompanyCreate) -> CompanyOut:
    domain = normalize_domain(data.website)
    dup = await find_duplicate_company(session, domain)
    if dup:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate company for domain {domain} (existing id {dup.id})",
        )
    company = Company(
        name=data.name,
        website=data.website,
        normalized_domain=domain,
        country=data.country,
        city=data.city,
        industry=data.industry,
        description=data.description,
        company_size=data.company_size,
        source_urls=data.source_urls,
        lead_status=data.lead_status.value,
        notes=data.notes,
        discovery_date=datetime.now(timezone.utc),
    )
    if data.tag_names:
        company.tags = await get_or_create_tags(session, data.tag_names)
    session.add(company)
    await session.flush()
    await session.refresh(company, ["tags"])
    return company_to_out(company)


async def update_company(session: AsyncSession, company_id: int, data: CompanyUpdate) -> CompanyOut:
    company = await load_company(session, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    payload = data.model_dump(exclude_unset=True)
    tag_names = payload.pop("tag_names", None)

    if "website" in payload:
        domain = normalize_domain(payload.get("website"))
        dup = await find_duplicate_company(session, domain, exclude_id=company_id)
        if dup:
            raise HTTPException(status_code=409, detail=f"Duplicate domain {domain}")
        company.normalized_domain = domain

    if "lead_status" in payload and payload["lead_status"] is not None:
        payload["lead_status"] = payload["lead_status"].value

    for key, val in payload.items():
        setattr(company, key, val)

    if tag_names is not None:
        company.tags = await get_or_create_tags(session, tag_names)

    await session.flush()
    await session.refresh(company, ["tags"])
    return company_to_out(company)


async def delete_company(session: AsyncSession, company_id: int) -> None:
    company = await load_company(session, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    await session.delete(company)


async def export_companies_csv(session: AsyncSession) -> str:
    result = await session.execute(select(Company).order_by(Company.id))
    companies = result.scalars().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "name",
            "website",
            "domain",
            "country",
            "city",
            "industry",
            "company_size",
            "lead_status",
            "description",
            "notes",
        ]
    )
    for c in companies:
        writer.writerow(
            [
                c.id,
                c.name,
                c.website or "",
                c.normalized_domain or "",
                c.country or "",
                c.city or "",
                c.industry or "",
                c.company_size or "",
                c.lead_status,
                (c.description or "").replace("\n", " "),
                (c.notes or "").replace("\n", " "),
            ]
        )
    return buf.getvalue()


async def import_companies_csv(session: AsyncSession, content: str) -> dict[str, int]:
    reader = csv.DictReader(io.StringIO(content))
    created = 0
    skipped = 0
    for row in reader:
        name = (row.get("name") or "").strip()
        if not name:
            skipped += 1
            continue
        website = (row.get("website") or row.get("domain") or "").strip() or None
        domain = normalize_domain(website)
        if domain and await find_duplicate_company(session, domain):
            skipped += 1
            continue
        status_raw = (row.get("lead_status") or LeadStatus.NEW.value).strip().lower()
        try:
            LeadStatus(status_raw)
        except ValueError:
            status_raw = LeadStatus.NEW.value
        company = Company(
            name=name,
            website=website,
            normalized_domain=domain,
            country=(row.get("country") or "").strip() or None,
            city=(row.get("city") or "").strip() or None,
            industry=(row.get("industry") or "").strip() or None,
            company_size=(row.get("company_size") or "").strip() or None,
            description=(row.get("description") or "").strip() or None,
            notes=(row.get("notes") or "").strip() or None,
            lead_status=status_raw,
            discovery_date=datetime.now(timezone.utc),
        )
        session.add(company)
        created += 1
    return {"created": created, "skipped": skipped}

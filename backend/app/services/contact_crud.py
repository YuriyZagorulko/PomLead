import csv
import io
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import EmailStatus
from app.models import Company, Contact
from app.schemas.crm import ContactCreate, ContactOut, ContactUpdate, PaginatedContacts
from app.services.companies import get_or_create_tags


def contact_to_out(contact: Contact, company_name: str | None = None) -> ContactOut:
    out = ContactOut.model_validate(contact)
    out.company_name = company_name
    return out


async def list_contacts(
    session: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 25,
    search: str | None = None,
    email_status: str | None = None,
    company_id: int | None = None,
) -> PaginatedContacts:
    q = (
        select(Contact, Company.name)
        .outerjoin(Company, Contact.company_id == Company.id)
        .options(selectinload(Contact.tags))
    )
    count_q = select(func.count(Contact.id))

    if search:
        like = f"%{search}%"
        filt = or_(
            Contact.first_name.ilike(like),
            Contact.last_name.ilike(like),
            Contact.email.ilike(like),
            Contact.job_title.ilike(like),
        )
        q = q.where(filt)
        count_q = count_q.where(filt)
    if email_status:
        q = q.where(Contact.email_status == email_status)
        count_q = count_q.where(Contact.email_status == email_status)
    if company_id:
        q = q.where(Contact.company_id == company_id)
        count_q = count_q.where(Contact.company_id == company_id)

    total = (await session.execute(count_q)).scalar_one()
    q = q.order_by(Contact.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await session.execute(q)).all()
    items = [contact_to_out(c, cn) for c, cn in rows]
    return PaginatedContacts(items=items, total=total, page=page, page_size=page_size)


async def get_contact(session: AsyncSession, contact_id: int) -> ContactOut:
    result = await session.execute(
        select(Contact, Company.name)
        .outerjoin(Company, Contact.company_id == Company.id)
        .options(selectinload(Contact.tags))
        .where(Contact.id == contact_id)
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Contact not found")
    contact, company_name = row
    return contact_to_out(contact, company_name)


async def create_contact(session: AsyncSession, data: ContactCreate) -> ContactOut:
    if data.company_id:
        c = await session.get(Company, data.company_id)
        if not c:
            raise HTTPException(status_code=400, detail="Invalid company_id")
    contact = Contact(
        company_id=data.company_id,
        first_name=data.first_name,
        last_name=data.last_name,
        job_title=data.job_title,
        linkedin_url=data.linkedin_url,
        email=data.email,
        email_source=data.email_source,
        email_status=data.email_status.value,
        notes=data.notes,
    )
    if data.tag_names:
        contact.tags = await get_or_create_tags(session, data.tag_names)
    session.add(contact)
    await session.flush()
    company_name = None
    if contact.company_id:
        company = await session.get(Company, contact.company_id)
        company_name = company.name if company else None
    await session.refresh(contact, ["tags"])
    return contact_to_out(contact, company_name)


async def update_contact(session: AsyncSession, contact_id: int, data: ContactUpdate) -> ContactOut:
    result = await session.execute(
        select(Contact).options(selectinload(Contact.tags)).where(Contact.id == contact_id)
    )
    contact = result.scalar_one_or_none()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")

    payload = data.model_dump(exclude_unset=True)
    tag_names = payload.pop("tag_names", None)

    if "email_status" in payload and payload["email_status"] is not None:
        payload["email_status"] = payload["email_status"].value
        if payload["email_status"] == EmailStatus.VERIFIED.value:
            contact.last_verification_date = datetime.now(timezone.utc)

    if "company_id" in payload and payload["company_id"] is not None:
        c = await session.get(Company, payload["company_id"])
        if not c:
            raise HTTPException(status_code=400, detail="Invalid company_id")

    for key, val in payload.items():
        setattr(contact, key, val)

    if tag_names is not None:
        contact.tags = await get_or_create_tags(session, tag_names)

    await session.flush()
    company_name = None
    if contact.company_id:
        company = await session.get(Company, contact.company_id)
        company_name = company.name if company else None
    await session.refresh(contact, ["tags"])
    return contact_to_out(contact, company_name)


async def delete_contact(session: AsyncSession, contact_id: int) -> None:
    contact = await session.get(Contact, contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    await session.delete(contact)


async def export_contacts_csv(session: AsyncSession) -> str:
    result = await session.execute(
        select(Contact, Company.name).outerjoin(Company, Contact.company_id == Company.id).order_by(Contact.id)
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "company_id",
            "company_name",
            "first_name",
            "last_name",
            "job_title",
            "email",
            "email_source",
            "email_status",
            "linkedin_url",
            "suppressed",
            "notes",
        ]
    )
    for contact, company_name in result.all():
        writer.writerow(
            [
                contact.id,
                contact.company_id or "",
                company_name or "",
                contact.first_name or "",
                contact.last_name or "",
                contact.job_title or "",
                contact.email or "",
                contact.email_source or "",
                contact.email_status,
                contact.linkedin_url or "",
                contact.suppressed,
                (contact.notes or "").replace("\n", " "),
            ]
        )
    return buf.getvalue()


async def import_contacts_csv(session: AsyncSession, content: str) -> dict[str, int]:
    reader = csv.DictReader(io.StringIO(content))
    created = 0
    skipped = 0
    for row in reader:
        email = (row.get("email") or "").strip() or None
        first = (row.get("first_name") or "").strip() or None
        last = (row.get("last_name") or "").strip() or None
        if not email and not first and not last:
            skipped += 1
            continue
        company_id_raw = (row.get("company_id") or "").strip()
        company_id = int(company_id_raw) if company_id_raw.isdigit() else None
        if company_id:
            if not await session.get(Company, company_id):
                skipped += 1
                continue
        status_raw = (row.get("email_status") or EmailStatus.UNKNOWN.value).strip().lower()
        try:
            EmailStatus(status_raw)
        except ValueError:
            status_raw = EmailStatus.UNKNOWN.value
        suppressed = str(row.get("suppressed", "")).lower() in ("1", "true", "yes")
        contact = Contact(
            company_id=company_id,
            first_name=first,
            last_name=last,
            job_title=(row.get("job_title") or "").strip() or None,
            email=email,
            email_source=(row.get("email_source") or "").strip() or None,
            email_status=status_raw,
            linkedin_url=(row.get("linkedin_url") or "").strip() or None,
            notes=(row.get("notes") or "").strip() or None,
            suppressed=suppressed,
        )
        session.add(contact)
        created += 1
    return {"created": created, "skipped": skipped}


def contact_eligible_for_sending(contact: Contact) -> bool:
    """Business rule for outreach (Stage 5); used in tests."""
    if contact.suppressed or contact.do_not_contact:
        return False
    if contact.email_status in (EmailStatus.SUPPRESSED.value, EmailStatus.INVALID.value, EmailStatus.BOUNCED.value):
        return False
    if contact.email_status == EmailStatus.INFERRED.value:
        return False
    if not contact.email:
        return False
    return True

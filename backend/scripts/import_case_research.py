"""Import external company case research into the PomLead CRM database.

Imports researched companies, people, and projects from external case-study
research (e.g. ScienceSoft, Cleveroad) into the local development database.

Applies two levels of tags to every imported/matched record:
  1. from_company_cases  (general tag)
  2. <source-company>    (e.g. ScienceSoft, Cleveroad)

Idempotent: safe to rerun — no duplicate records, tags, or relationships.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import AsyncSessionLocal  # noqa: E402
from app.models.crm_foundation import (

    CrmCompany,
    CrmCompanyPerson,
    CrmCompanyProject,
    CrmPerson,
    CrmProject,
    CrmProjectPerson,
)
from app.models.crm_tags import CrmTag, CrmCompanyTag, CrmPersonTag, CrmProjectTag  # noqa: E402

RESEARCH_ROOT = Path(
    "/home/yuri/Desktop/my/projects/PomLead/research/external_companies"
)

GENERAL_TAG_NAME = "from_company_cases"
SOURCE_DATE = "2026-11-20"


def norm(s: str | None) -> str:
    if s is None:
        return ""
    return (
        s.lower()
        .strip()
        .replace("&", "and")
        .replace(".", "")
        .replace(",", "")
        .replace("  ", " ")
        .strip()
    )


def domain_from_url(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    if "://" in url:
        url = url.split("://", 1)[1]
    url = url.split("/", 1)[0]
    url = url.split("?", 1)[0]
    if url.startswith("www."):
        url = url[4:]
    return url or None


def prov_entry(
    source: str, source_url: str | None, checked_at: str, confidence: str
) -> dict[str, Any]:
    return {
        "source": source,
        "source_url": source_url,
        "checked_at": checked_at,
        "confidence": confidence,
    }


class ImportStats:
    def __init__(self) -> None:
        self.companies_new = 0
        self.companies_matched = 0
        self.people_new = 0
        self.people_matched = 0
        self.projects_new = 0
        self.projects_matched = 0
        self.company_people_links = 0
        self.company_project_links = 0
        self.project_person_links = 0
        self.tags_created = 0
        self.tag_links_created = 0


async def get_or_create_tag(
    session: AsyncSession,
    name: str,
    source_company: str | None = None,
    stats: ImportStats | None = None,
) -> CrmTag:
    normalized = norm(name)
    result = await session.execute(
        select(CrmTag).where(CrmTag.normalized_name == normalized)
    )
    tag = result.scalar_one_or_none()
    if tag:
        return tag
    tag = CrmTag(
        name=name,
        normalized_name=normalized,
        slug=normalized,
        tag_type="source" if source_company else "general",
        is_system=True,
        description=f"Auto-created during case-research import ({SOURCE_DATE})",
    )
    session.add(tag)
    await session.flush()
    if stats:
        stats.tags_created += 1
    print(f"  [TAG] Created: {name} (normalized={normalized})")
    return tag


async def link_tag(
    session: AsyncSession,
    tag: CrmTag,
    *,
    company_id: int | None = None,
    person_id: int | None = None,
    project_id: int | None = None,
    stats: ImportStats | None = None,
    source: str = "case_research_import",
) -> None:
    if company_id is not None:
        exists = await session.execute(
            select(CrmCompanyTag).where(
                CrmCompanyTag.company_id == company_id,
                CrmCompanyTag.tag_id == tag.id,
            )
        )
        if exists.scalar_one_or_none():
            return
        session.add(CrmCompanyTag(company_id=company_id, tag_id=tag.id, source=source))
    elif person_id is not None:
        exists = await session.execute(
            select(CrmPersonTag).where(
                CrmPersonTag.person_id == person_id,
                CrmPersonTag.tag_id == tag.id,
            )
        )
        if exists.scalar_one_or_none():
            return
        session.add(CrmPersonTag(person_id=person_id, tag_id=tag.id, source=source))
    elif project_id is not None:
        exists = await session.execute(
            select(CrmProjectTag).where(
                CrmProjectTag.project_id == project_id,
                CrmProjectTag.tag_id == tag.id,
            )
        )
        if exists.scalar_one_or_none():
            return
        session.add(CrmProjectTag(project_id=project_id, tag_id=tag.id, source=source))
    if stats:
        stats.tag_links_created += 1


async def find_company_by_domain(
    session: AsyncSession, website: str | None
) -> int | None:
    if not website:
        return None
    domain = domain_from_url(website)
    if not domain:
        return None
    result = await session.execute(
        select(CrmCompany).where(CrmCompany.normalized_domain == domain)
    )
    row = result.scalar_one_or_none()
    return row.id if row else None


async def find_company_by_name(
    session: AsyncSession, name: str
) -> int | None:
    result = await session.execute(
        select(CrmCompany).where(CrmCompany.name == name)
    )
    row = result.scalar_one_or_none()
    return row.id if row else None


async def find_company_fuzzy(
    session: AsyncSession, name: str
) -> int | None:
    """Find a company by exact name, normalized name, or fuzzy match."""
    if not name:
        return None
    # Exact match
    existing = await find_company_by_name(session, name)
    if existing:
        return existing
    # Normalized match against all companies
    norm_name = norm(name)
    result = await session.execute(select(CrmCompany))
    for c in result.scalars().all():
        if norm(c.name) == norm_name:
            return c.id
        # Contains match
        if norm_name in norm(c.name) or norm(c.name) in norm_name:
            return c.id
    return None


async def find_person_by_name_only(
    session: AsyncSession, full_name: str, source: str | None = None
) -> int | None:
    """Find a person by full name alone, optionally filtered by source."""
    if not full_name:
        return None
    q = select(CrmPerson).where(CrmPerson.full_name == full_name)
    if source:
        q = q.where(CrmPerson.source == source)
    q = q.limit(1)
    result = await session.execute(q)
    row = result.scalar()
    return row.id if row else None


async def find_person_by_linkedin(
    session: AsyncSession, linkedin_url: str | None
) -> int | None:
    if not linkedin_url:
        return None
    result = await session.execute(
        select(CrmPerson).where(CrmPerson.linkedin_url == linkedin_url)
    )
    row = result.scalar_one_or_none()
    return row.id if row else None


async def find_person_by_name_company(
    session: AsyncSession, full_name: str, company_id: int | None
) -> int | None:
    if company_id is None:
        return None
    result = await session.execute(
        select(CrmPerson)
        .join(CrmCompanyPerson, CrmCompanyPerson.person_id == CrmPerson.id)
        .where(
            CrmCompanyPerson.company_id == company_id,
            CrmPerson.full_name == full_name,
        )
        .limit(1)
    )
    row = result.scalar()
    return row.id if row else None


def make_provenance(
    source_label: str,
    source_url: str | None,
    fields: dict[str, str],
    checked_at: str = SOURCE_DATE,
    confidence: str = "confirmed",
) -> dict[str, Any]:
    prov: dict[str, Any] = {}
    for field, url in fields.items():
        prov[field] = prov_entry(source_label, url, checked_at, confidence)
    return prov


async def import_sciencesoft(
    session: AsyncSession, stats: ImportStats
) -> dict[str, int]:
    """Import ScienceSoft research data. Returns name->id maps."""
    print("\n" + "=" * 60)
    print("IMPORTING SCIENCESOFT DATA")
    print("=" * 60)

    research_dir = RESEARCH_ROOT / "sciencesoft"

    with open(research_dir / "clients.json") as f:
        clients = json.load(f)
    with open(research_dir / "people.json") as f:
        people = json.load(f)
    with open(research_dir / "projects.json") as f:
        projects = json.load(f)

    confirmed_with_web = [
        c for c in clients if c.get("client_status") == "CONFIRMED" and c.get("website")
    ]
    print(f"\nConfirmed clients with websites: {len(confirmed_with_web)}")

    general_tag = await get_or_create_tag(
        session, GENERAL_TAG_NAME, stats=stats
    )
    soft_tag = await get_or_create_tag(
        session, "ScienceSoft", source_company="ScienceSoft", stats=stats
    )

    company_name_to_id: dict[str, int] = {}

    # --- Import Companies ---
    print("\n--- Importing companies ---")
    for client in confirmed_with_web:
        name = client["official_name"]
        website = client.get("website")
        country = client.get("country")
        industry = client.get("industry")
        description = client.get("description")
        linkedin_company_url = client.get("linkedin_company_url")
        phones_raw = client.get("phones") or []
        phones = []
        for ph in phones_raw:
            if isinstance(ph, dict):
                phones.append(ph.get("number", ""))
            elif isinstance(ph, str):
                phones.append(ph)
        project_urls = client.get("project_urls") or []

        existing_id = await find_company_by_domain(session, website)
        if existing_id is None:
            existing_id = await find_company_by_name(session, name)

        if existing_id is not None:
            company = await session.get(CrmCompany, existing_id)
            updated = False
            if not company.website and website:
                company.website = website
                updated = True
            if not company.normalized_domain and website:
                company.normalized_domain = domain_from_url(website)
                updated = True
            if not company.country and country:
                company.country = country
                updated = True
            if not company.description and description:
                company.description = description
                updated = True
            if not company.linkedin_url and linkedin_company_url:
                company.linkedin_url = linkedin_company_url
                updated = True
            if not company.phone and phones:
                company.phone = phones[0] if phones else None
                updated = True
            if updated:
                prov = {}
                if company.provenance_json:
                    try:
                        prov = json.loads(company.provenance_json)
                    except json.JSONDecodeError:
                        prov = {}
                new_prov = make_provenance(
                    "ScienceSoft research", website, {"website": website}
                )
                prov.update(new_prov)
                company.provenance_json = json.dumps(prov)
                company.source = company.source or "ScienceSoft research"
                company.identification_status = "confirmed"
                stats.companies_matched += 1
                print(f"  [MATCHED] Company: {name} (enriched)")
            else:
                stats.companies_matched += 1
                print(f"  [MATCHED] Company: {name} (no changes)")
        else:
            company = CrmCompany(
                name=name,
                website=website,
                normalized_domain=domain_from_url(website),
                country=country,
                description=description,
                linkedin_url=linkedin_company_url,
                phone=phones[0] if phones else None,
                source="ScienceSoft research",
                data_status="unconfirmed",
                identification_status="confirmed",
                provenance_json=json.dumps(
                    make_provenance(
                        "ScienceSoft research",
                        website,
                        {
                            "name": website,
                            "website": website,
                            "description": website,
                            "country": website,
                            "linkedin_url": linkedin_company_url or website,
                        },
                    )
                ),
                sources_json=json.dumps(
                    [
                        {"label": "sciencesoft case study", "url": u}
                        for u in project_urls
                    ]
                    + [
                        {"label": "scienceSoft", "url": "https://www.scnsoft.com/"}
                    ]
                ),
            )
            session.add(company)
            await session.flush()
            stats.companies_new += 1
            print(f"  [NEW] Company: {name}")

        company_name_to_id[norm(name)] = company.id

        await link_tag(session, general_tag, company_id=company.id, stats=stats)
        await link_tag(session, soft_tag, company_id=company.id, stats=stats)

    # --- Import People ---
    print("\n--- Importing people ---")
    person_name_to_id: dict[str, int] = {}
    for p in people:
        full_name = p["full_name"]
        current_title = p.get("current_title")
        current_company_name = p.get("current_company")
        linkedin_url = p.get("linkedin_url")
        location = p.get("location")
        emails = p.get("emails") or []
        bio = p.get("bio")
        project_role = p.get("project_role")
        sources = p.get("sources") or []

        company_id = None
        if current_company_name:
            company_id = company_name_to_id.get(norm(current_company_name))
            if company_id is None:
                company_id = await find_company_fuzzy(session, current_company_name)
                if company_id is not None:
                    company_name_to_id[norm(current_company_name)] = company_id

        existing_id = None
        if linkedin_url:
            existing_id = await find_person_by_linkedin(session, linkedin_url)
        if existing_id is None and company_id is not None:
            existing_id = await find_person_by_name_company(
                session, full_name, company_id
            )
        if existing_id is None:
            existing_id = await find_person_by_name_only(
                session, full_name, source="ScienceSoft research"
            )

        primary_email = None
        primary_email_status = "not_found"
        for e in emails:
            addr = e.get("address")
            if addr:
                primary_email = addr
                vs = e.get("verification_status", "not_found")
                if vs in ("valid",):
                    primary_email_status = "valid"
                elif vs in ("unknown",):
                    primary_email_status = "unknown"
                else:
                    primary_email_status = "not_found"
                break

        additional_emails = []
        for e in emails:
            addr = e.get("address")
            if addr and addr != primary_email:
                additional_emails.append(addr)

        if existing_id is not None:
            person = await session.get(CrmPerson, existing_id)
            updated = False
            if not person.linkedin_url and linkedin_url:
                person.linkedin_url = linkedin_url
                updated = True
            if not person.primary_email and primary_email:
                person.primary_email = primary_email
                person.primary_email_status = primary_email_status
                updated = True
            if not person.job_title and current_title:
                person.job_title = current_title
                updated = True
            if not person.country and location:
                person.country = location
                updated = True
            if updated:
                prov = {}
                if person.provenance_json:
                    try:
                        prov = json.loads(person.provenance_json)
                    except json.JSONDecodeError:
                        prov = {}
                first_url = sources[0].get("source_url") if sources else None
                new_prov = make_provenance(
                    "ScienceSoft research",
                    first_url,
                    {
                        "full_name": first_url,
                        "job_title": first_url,
                        "linkedin_url": linkedin_url,
                        "primary_email": first_url,
                    },
                )
                prov.update(new_prov)
                person.provenance_json = json.dumps(prov)
                person.source = person.source or "ScienceSoft research"
                stats.people_matched += 1
                print(f"  [MATCHED] Person: {full_name} (enriched)")
            else:
                stats.people_matched += 1
                print(f"  [MATCHED] Person: {full_name} (no changes)")
        else:
            person = CrmPerson(
                full_name=full_name,
                job_title=current_title,
                linkedin_url=linkedin_url,
                primary_email=primary_email,
                primary_email_status=primary_email_status,
                additional_emails_json=(
                    json.dumps(additional_emails) if additional_emails else None
                ),
                country=location,
                source="ScienceSoft research",
                data_status="unconfirmed",
                provenance_json=json.dumps(
                    make_provenance(
                        "ScienceSoft research",
                        sources[0].get("source_url") if sources else None,
                        {
                            "full_name": sources[0].get("source_url")
                            if sources
                            else None,
                            "job_title": sources[0].get("source_url")
                            if sources
                            else None,
                            "linkedin_url": linkedin_url,
                            "primary_email": sources[0].get("source_url")
                            if sources
                            else None,
                        },
                    )
                ),
                sources_json=json.dumps(
                    [
                        {"label": s.get("source_type", "source"), "url": s.get("source_url")}
                        for s in sources
                        if s.get("source_url")
                    ]
                ),
            )
            session.add(person)
            await session.flush()
            stats.people_new += 1
            print(f"  [NEW] Person: {full_name}")

        person_name_to_id[norm(full_name)] = person.id

        await link_tag(session, general_tag, person_id=person.id, stats=stats)
        await link_tag(session, soft_tag, person_id=person.id, stats=stats)

        if company_id is not None:
            dedupe_key = f"{company_id}\x1f{person.id}\x1f{norm(current_title or '')}\x1f\x1fcurrent"
            exists = await session.execute(
                select(CrmCompanyPerson).where(
                    CrmCompanyPerson.dedupe_key == dedupe_key
                )
            )
            if not exists.scalar_one_or_none():
                session.add(
                    CrmCompanyPerson(
                        company_id=company_id,
                        person_id=person.id,
                        job_title=current_title,
                        relationship_type="CURRENT",
                        is_current=True,
                        notes=project_role,
                        dedupe_key=dedupe_key,
                    )
                )
                stats.company_people_links += 1

    # --- Import Projects ---
    print("\n--- Importing projects ---")
    client_to_company_id: dict[str, int] = {}
    for client in confirmed_with_web:
        client_to_company_id[norm(client["official_name"])] = company_name_to_id[
            norm(client["official_name"])
        ]

    for p in projects:
        client_name = p.get("client_name")
        client_status = p.get("client_status")
        if client_status != "CONFIRMED":
            continue
        if norm(client_name) not in client_to_company_id:
            continue

        project_name = p.get("project_name")
        case_study_url = p.get("case_study_url")
        description = p.get("description")

        company_id = client_to_company_id[norm(client_name)]

        existing_id = None
        if case_study_url:
            result = await session.execute(
                select(CrmProject).where(CrmProject.notes == case_study_url).limit(1)
            )
            row = result.scalar()
            if row:
                existing_id = row.id
        if existing_id is None:
            # Fallback: match by project name + client company
            result = await session.execute(
                select(CrmProject).join(
                    CrmCompanyProject, CrmCompanyProject.project_id == CrmProject.id
                ).where(
                    CrmProject.name == project_name,
                    CrmCompanyProject.company_id == company_id,
                ).limit(1)
            )
            row = result.scalar()
            if row:
                existing_id = row.id

        if existing_id is not None:
            stats.projects_matched += 1
            print(f"  [MATCHED] Project: {project_name}")
            project_id = existing_id
        else:
            project = CrmProject(
                name=project_name,
                description=description,
                website=None,
                industry=None,
                notes=case_study_url,
                source="ScienceSoft research",
                data_status="unconfirmed",
                identification_status="confirmed",
                provenance_json=json.dumps(
                    make_provenance(
                        "ScienceSoft research",
                        case_study_url,
                        {
                            "name": case_study_url,
                            "description": case_study_url,
                        },
                    )
                ),
                sources_json=json.dumps(
                    [{"label": "scienceSoft case study", "url": case_study_url}]
                    if case_study_url
                    else []
                ),
            )
            session.add(project)
            await session.flush()
            stats.projects_new += 1
            print(f"  [NEW] Project: {project_name}")
            project_id = project.id

        await link_tag(session, general_tag, project_id=project_id, stats=stats)
        await link_tag(session, soft_tag, project_id=project_id, stats=stats)

        dedupe_key = f"{company_id}\x1f{project_id}\x1f"
        exists = await session.execute(
            select(CrmCompanyProject).where(
                CrmCompanyProject.dedupe_key == dedupe_key
            )
        )
        if not exists.scalar_one_or_none():
            session.add(
                CrmCompanyProject(
                    company_id=company_id,
                    project_id=project_id,
                    relationship_type="CLIENT",
                    notes=None,
                    dedupe_key=dedupe_key,
                )
            )
            stats.company_project_links += 1

    return company_name_to_id, person_name_to_id


async def tag_existing_cleveroad(session: AsyncSession, stats: ImportStats) -> None:
    """Add from_company_cases tag to existing Cleveroad records."""
    print("\n" + "=" * 60)
    print("TAGGING EXISTING CLEVEROAD RECORDS WITH from_company_cases")
    print("=" * 60)

    general_tag = await get_or_create_tag(
        session, GENERAL_TAG_NAME, stats=stats
    )

    result = await session.execute(select(CrmCompany))
    companies = result.scalars().all()
    for c in companies:
        await link_tag(session, general_tag, company_id=c.id, stats=stats)
    print(f"  Tagged {len(companies)} companies with {GENERAL_TAG_NAME}")

    result = await session.execute(select(CrmPerson))
    people = result.scalars().all()
    for p in people:
        await link_tag(session, general_tag, person_id=p.id, stats=stats)
    print(f"  Tagged {len(people)} people with {GENERAL_TAG_NAME}")

    result = await session.execute(select(CrmProject))
    projects = result.scalars().all()
    for p in projects:
        await link_tag(session, general_tag, project_id=p.id, stats=stats)
    print(f"  Tagged {len(projects)} projects with {GENERAL_TAG_NAME}")


async def pre_import_report(session: AsyncSession) -> None:
    """Print pre-import validation report."""
    print("=" * 60)
    print("PRE-IMPORT VALIDATION REPORT")
    print("=" * 60)

    result = await session.execute(select(CrmCompany))
    companies = result.scalars().all()
    result = await session.execute(select(CrmPerson))
    people = result.scalars().all()
    result = await session.execute(select(CrmProject))
    projects = result.scalars().all()
    result = await session.execute(select(CrmTag))
    tags = result.scalars().all()

    print(f"\nCurrent database state:")
    print(f"  Companies: {len(companies)}")
    print(f"  People: {len(people)}")
    print(f"  Projects: {len(projects)}")
    print(f"  Tags: {len(tags)}")
    for t in tags:
        print(f"    - {t.name} (normalized: {t.normalized_name})")

    research_dir = RESEARCH_ROOT / "sciencesoft"
    with open(research_dir / "clients.json") as f:
        clients = json.load(f)
    with open(research_dir / "people.json") as f:
        people_data = json.load(f)
    with open(research_dir / "projects.json") as f:
        projects_data = json.load(f)

    confirmed_with_web = [
        c for c in clients if c.get("client_status") == "CONFIRMED" and c.get("website")
    ]
    confirmed_projects = [
        p
        for p in projects_data
        if p.get("client_status") == "CONFIRMED"
        and norm(p.get("client_name", ""))
        in {norm(c["official_name"]) for c in confirmed_with_web}
    ]

    print(f"\nScienceSoft research data to import:")
    print(f"  Confirmed clients with websites: {len(confirmed_with_web)}")
    print(f"  People records: {len(people_data)}")
    print(f"  Projects (confirmed clients only): {len(confirmed_projects)}")
    print(f"  Expected new companies: ~{len(confirmed_with_web)}")
    print(f"  Expected new people: ~{len(people_data)}")
    print(f"  Expected new projects: ~{len(confirmed_projects)}")


async def post_import_verification(session: AsyncSession) -> None:
    """Post-import verification report."""
    print("\n" + "=" * 60)
    print("POST-IMPORT VERIFICATION REPORT")
    print("=" * 60)

    result = await session.execute(select(CrmCompany))
    companies = result.scalars().all()
    result = await session.execute(select(CrmPerson))
    people = result.scalars().all()
    result = await session.execute(select(CrmProject))
    projects = result.scalars().all()
    result = await session.execute(select(CrmTag))
    tags = result.scalars().all()

    print(f"\nDatabase state after import:")
    print(f"  Companies: {len(companies)}")
    print(f"  People: {len(people)}")
    print(f"  Projects: {len(projects)}")
    print(f"  Tags: {len(tags)}")
    for t in tags:
        print(f"    - {t.name} (normalized: {t.normalized_name}, system: {t.is_system})")

    general_tag = await session.execute(
        select(CrmTag).where(CrmTag.normalized_name == norm(GENERAL_TAG_NAME))
    )
    general_tag = general_tag.scalar_one_or_none()
    soft_tag = await session.execute(
        select(CrmTag).where(CrmTag.normalized_name == norm("ScienceSoft"))
    )
    soft_tag = soft_tag.scalar_one_or_none()

    if general_tag:
        cc = await session.execute(
            select(CrmCompanyTag).where(CrmCompanyTag.tag_id == general_tag.id)
        )
        cp = await session.execute(
            select(CrmPersonTag).where(CrmPersonTag.tag_id == general_tag.id)
        )
        pr = await session.execute(
            select(CrmProjectTag).where(CrmProjectTag.tag_id == general_tag.id)
        )
        print(f"\n  {GENERAL_TAG_NAME} tag links:")
        print(f"    Companies: {len(cc.scalars().all())}")
        print(f"    People: {len(cp.scalars().all())}")
        print(f"    Projects: {len(pr.scalars().all())}")

    if soft_tag:
        cc = await session.execute(
            select(CrmCompanyTag).where(CrmCompanyTag.tag_id == soft_tag.id)
        )
        cp = await session.execute(
            select(CrmPersonTag).where(CrmPersonTag.tag_id == soft_tag.id)
        )
        pr = await session.execute(
            select(CrmProjectTag).where(CrmProjectTag.tag_id == soft_tag.id)
        )
        print(f"\n  ScienceSoft tag links:")
        print(f"    Companies: {len(cc.scalars().all())}")
        print(f"    People: {len(cp.scalars().all())}")
        print(f"    Projects: {len(pr.scalars().all())}")

    print(f"\n  Checking ScienceSoft records for missing tags...")
    if general_tag and soft_tag:
        soft_companies = await session.execute(
            select(CrmCompany).where(CrmCompany.source.like("%ScienceSoft%"))
        )
        missing = 0
        for c in soft_companies.scalars().all():
            has_general = await session.execute(
                select(CrmCompanyTag).where(
                    CrmCompanyTag.company_id == c.id,
                    CrmCompanyTag.tag_id == general_tag.id,
                )
            )
            has_soft = await session.execute(
                select(CrmCompanyTag).where(
                    CrmCompanyTag.company_id == c.id,
                    CrmCompanyTag.tag_id == soft_tag.id,
                )
            )
            if not has_general.scalar_one_or_none() or not has_soft.scalar_one_or_none():
                print(f"    MISSING TAG: Company {c.name} (id={c.id})")
                missing += 1
        if missing == 0:
            print("    All ScienceSoft companies have both tags ✓")

    result = await session.execute(select(CrmCompanyPerson))
    cp_links = result.scalars().all()
    result = await session.execute(select(CrmCompanyProject))
    cp_links_proj = result.scalars().all()
    result = await session.execute(select(CrmProjectPerson))
    pp_links = result.scalars().all()
    print(f"\n  Relationships:")
    print(f"    Company-Person: {len(cp_links)}")
    print(f"    Company-Project: {len(cp_links_proj)}")
    print(f"    Project-Person: {len(pp_links)}")

    result = await session.execute(select(CrmPerson).where(CrmPerson.primary_email.is_not(None)))
    people_with_email = result.scalars().all()
    print(f"\n  People with email: {len(people_with_email)}")
    for p in people_with_email:
        print(f"    {p.full_name}: {p.primary_email} ({p.primary_email_status})")


async def main() -> None:
    stats = ImportStats()

    async with AsyncSessionLocal() as session:
        # 1. Pre-import validation
        await pre_import_report(session)

        # 2. Create/get tags
        general_tag = await get_or_create_tag(
            session, GENERAL_TAG_NAME, stats=stats
        )
        soft_tag = await get_or_create_tag(
            session, "ScienceSoft", source_company="ScienceSoft", stats=stats
        )
        await session.commit()

        # 3. Import ScienceSoft data
        await import_sciencesoft(session, stats)
        await session.commit()

        # 4. Tag existing Cleveroad records
        await tag_existing_cleveroad(session, stats)
        await session.commit()

        # 5. Post-import verification
        await post_import_verification(session)

        # 6. Print summary
        print("\n" + "=" * 60)
        print("IMPORT SUMMARY")
        print("=" * 60)
        print(f"  Companies:  new={stats.companies_new}, matched={stats.companies_matched}")
        print(f"  People:     new={stats.people_new}, matched={stats.people_matched}")
        print(f"  Projects:   new={stats.projects_new}, matched={stats.projects_matched}")
        print(f"  Tags created: {stats.tags_created}")
        print(f"  Tag links created: {stats.tag_links_created}")
        print(f"  Company-Person links: {stats.company_people_links}")
        print(f"  Company-Project links: {stats.company_project_links}")
        print(f"  Project-Person links: {stats.project_person_links}")


if __name__ == "__main__":
    asyncio.run(main())

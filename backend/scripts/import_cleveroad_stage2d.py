"""Import the approved Cleveroad preview into the local PomLead CRM.

One transaction. Cere Network is excluded. The import stops without writing
when the CRM is not empty or the preview counts do not match the approval.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import func, select, text

from app.database import AsyncSessionLocal
from app.models.crm_foundation import (
    CrmCompany,
    CrmCompanyPerson,
    CrmCompanyProject,
    CrmPerson,
    CrmProject,
    CrmProjectPerson,
)
from app.schemas.crm_foundation import CompanyWrite, PersonWrite, ProjectWrite
from app.services import crm_foundation as crm

SOURCE = "Cleveroad research 2026-11-18"
EXCLUDED_COMPANY = "cere network"


def _blank(value: str | None) -> str | None:
    text_value = (value or "").strip()
    return text_value or None


def _load(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _links(cell: str | None) -> list[dict[str, str | None]]:
    links = []
    seen: set[str] = set()
    for part in (cell or "").split("|"):
        url = part.strip()
        if not url or url in seen:
            continue
        seen.add(url)
        if url.startswith(("http://", "https://")):
            links.append({"label": (urlparse(url).netloc or "source")[:256], "url": url})
        else:
            links.append({"label": url[:256], "url": None})
    return links


def _provenance(cell: str | None) -> dict | None:
    text_value = _blank(cell)
    if text_value is None:
        return None
    data = json.loads(text_value)
    return data or None


def _prepare(preview_dir: Path) -> dict:
    companies = _load(preview_dir / "companies-preview.csv")
    projects = _load(preview_dir / "projects-preview.csv")
    people = _load(preview_dir / "people-preview.csv")
    relationships = _load(preview_dir / "relationships-preview.csv")
    if not companies or not projects or not people or not relationships:
        raise RuntimeError("Stage 2C preview files are missing or empty")

    excluded = [row for row in companies if row["name"].casefold() == EXCLUDED_COMPANY]
    if len(excluded) != 1:
        raise RuntimeError(f"Expected exactly one Cere Network preview row, found {len(excluded)}")
    excluded_projects = [row for row in projects if row["source_company"].casefold() == EXCLUDED_COMPANY]
    if len(excluded_projects) != 1:
        raise RuntimeError(f"Expected exactly one Cere project, found {len(excluded_projects)}")

    companies = [row for row in companies if row["name"].casefold() != EXCLUDED_COMPANY]
    projects = [row for row in projects if row["source_company"].casefold() != EXCLUDED_COMPANY]
    relationships = [
        row
        for row in relationships
        if row["from_name"].casefold() != EXCLUDED_COMPANY and row["to_name"].casefold() != EXCLUDED_COMPANY
        and "cere network" not in row["from_name"].casefold()
        and "cere network" not in row["to_name"].casefold()
    ]
    counts = Counter(row["relationship"] for row in relationships)
    ident = Counter(row["identification_status"] for row in companies)
    emails = Counter(row["general_email_status"] for row in companies)
    expected = {
        "companies": 40,
        "confirmed": 33,
        "probable": 7,
        "projects": 40,
        "people": 29,
        "company_project": 40,
        "company_person": 29,
        "project_person": 6,
        "unknown_email": 10,
        "not_found_email": 30,
        "current_people": 19,
    }
    actual = {
        "companies": len(companies),
        "confirmed": ident["confirmed"],
        "probable": ident["probable"],
        "projects": len(projects),
        "people": len(people),
        "company_project": counts["company_project"],
        "company_person": counts["company_person"],
        "project_person": counts["project_person"],
        "unknown_email": emails["unknown"],
        "not_found_email": emails["not_found"],
        "current_people": sum(1 for row in people if row["employment_status"] == "CURRENT"),
    }
    if actual != expected:
        raise RuntimeError(f"Approved counts do not match the filtered preview: {actual}")
    if any(row["data_status"] != "unconfirmed" for row in [*companies, *projects, *people]):
        raise RuntimeError("A preview row is not data_status=unconfirmed")
    if any(row["primary_email_status"] != "not_found" or _blank(row["primary_email"]) for row in people):
        raise RuntimeError("A person preview has an email or a status other than not_found")
    for label, rows, key in (("company", companies, "name"), ("project", projects, "name"), ("person", people, "full_name")):
        names = [row[key] for row in rows]
        if len(names) != len(set(names)):
            raise RuntimeError(f"Duplicate {label} names in the filtered preview")
    return {
        "companies": companies,
        "projects": projects,
        "people": people,
        "relationships": relationships,
        "excluded_project": excluded_projects[0]["name"],
    }


def _company_payload(row: dict[str, str]) -> CompanyWrite:
    custom = {
        "source_file": row["source_file"],
        "source_line": row["source_line"],
        "company_status": row["company_status"],
    }
    return CompanyWrite(
        name=row["name"],
        website=_blank(row["website"]),
        description=_blank(row["description"]),
        business_activity=_blank(row["business_activity"]),
        country=_blank(row["country"]),
        city=_blank(row["city"]),
        employee_range=_blank(row["employee_range"]),
        linkedin_url=_blank(row["linkedin_url"]),
        general_email=_blank(row["general_email"]),
        general_email_status=row["general_email_status"],
        phone=_blank(row["phone"]),
        notes=_blank(row["notes"]),
        source=SOURCE,
        data_status="unconfirmed",
        identification_status=row["identification_status"],
        sources=_links(row["sources"]),
        custom_fields={key: value for key, value in custom.items() if value},
        provenance=_provenance(row["provenance_json"]),
    )


def _project_payload(row: dict[str, str]) -> ProjectWrite:
    technologies = [part.strip() for part in row["technologies"].split(";") if part.strip()]
    custom = {
        "source_file": row["source_file"],
        "source_line": row["source_line"],
        "source_company": row["source_company"],
        "delivery_shape": row["delivery_shape"],
    }
    return ProjectWrite(
        name=row["name"],
        description=_blank(row["description"]),
        technologies=technologies,
        notes=_blank(row["notes"]),
        source=SOURCE,
        data_status="unconfirmed",
        identification_status=row["identification_status"],
        sources=_links(row["sources"]),
        custom_fields={key: value for key, value in custom.items() if value},
        provenance=_provenance(row["provenance_json"]),
    )


def _person_payload(row: dict[str, str]) -> PersonWrite:
    custom = {
        "source_file": row["source_file"],
        "source_row": row["source_row"],
        "source_company": row["source_company"],
        "employment_status": row["employment_status"],
    }
    return PersonWrite(
        first_name=_blank(row["first_name"]),
        last_name=_blank(row["last_name"]),
        full_name=row["full_name"],
        job_title=_blank(row["job_title"]),
        linkedin_url=_blank(row["linkedin_url"]),
        primary_email=None,
        primary_email_status="not_found",
        phone=_blank(row["phone"]),
        country=_blank(row["country"]),
        source=SOURCE,
        data_status="unconfirmed",
        sources=_links(row["source_urls"]),
        custom_fields={key: value for key, value in custom.items() if value},
        provenance=_provenance(row["provenance_json"]),
    )


async def _guard(session) -> None:
    database = await session.scalar(text("SELECT current_database()"))
    revision = await session.scalar(text("SELECT version_num FROM alembic_version"))
    if database != "pomlead":
        raise RuntimeError(f"Refusing to import into database {database}")
    if revision != "017_crm_identification":
        raise RuntimeError(f"Refusing to import at revision {revision}")
    counts = [
        await session.scalar(select(func.count()).select_from(model))
        for model in (CrmCompany, CrmProject, CrmPerson, CrmCompanyProject, CrmCompanyPerson, CrmProjectPerson)
    ]
    if counts != [0, 0, 0, 0, 0, 0]:
        raise RuntimeError(f"CRM is not empty {counts}. Import stopped without changes.")


async def _verify(session, prepared: dict) -> None:
    companies = (await session.scalars(select(CrmCompany))).all()
    projects = (await session.scalars(select(CrmProject))).all()
    people = (await session.scalars(select(CrmPerson))).all()
    company_projects = (await session.scalars(select(CrmCompanyProject))).all()
    company_people = (await session.scalars(select(CrmCompanyPerson))).all()
    project_people = (await session.scalars(select(CrmProjectPerson))).all()
    if [len(companies), len(projects), len(people), len(company_projects), len(company_people), len(project_people)] != [40, 40, 29, 40, 29, 6]:
        raise RuntimeError("Imported counts do not match the approval")
    if any(row.data_status != "unconfirmed" for row in [*companies, *projects, *people]):
        raise RuntimeError("A record was not stored as unconfirmed")
    ident = Counter(row.identification_status for row in companies)
    if ident["confirmed"] != 33 or ident["probable"] != 7:
        raise RuntimeError(f"Company identification counts are {dict(ident)}")
    if Counter(row.identification_status for row in projects) != ident:
        raise RuntimeError("Project identification does not match the companies")
    emails = Counter(row.general_email_status for row in companies)
    if emails["unknown"] != 10 or emails["not_found"] != 30:
        raise RuntimeError(f"Company email statuses are {dict(emails)}")
    if any(row.primary_email or row.primary_email_status != "not_found" for row in people):
        raise RuntimeError("A person received an email or a status other than not_found")
    names = {row.name.casefold() for row in companies}
    if "cere network" in names or "anonymous" in names or any("hw media" in name for name in names):
        raise RuntimeError("Cere, an anonymous company, or HW Media was stored")
    if len({row.full_name.casefold() for row in people}) != 29:
        raise RuntimeError("People names are not unique")
    if sum(1 for link in company_people if link.is_current) != 19:
        raise RuntimeError("CURRENT company-person links are not 19")
    company_ids = {row.id for row in companies}
    project_ids = {row.id for row in projects}
    person_ids = {row.id for row in people}
    for link in company_projects:
        if link.company_id not in company_ids or link.project_id not in project_ids:
            raise RuntimeError("A company-project link does not resolve")
    for link in company_people:
        if link.company_id not in company_ids or link.person_id not in person_ids:
            raise RuntimeError("A company-person link does not resolve")
    for link in project_people:
        if link.project_id not in project_ids or link.person_id not in person_ids:
            raise RuntimeError("A project-person link does not resolve")
    preview_with_provenance = sum(1 for row in prepared["companies"] if _blank(row["provenance_json"]))
    stored_with_provenance = sum(1 for row in companies if row.provenance_json)
    if stored_with_provenance != preview_with_provenance:
        raise RuntimeError("Company provenance was not stored for every preview row that had it")


async def import_preview(preview_dir: Path) -> None:
    prepared = _prepare(preview_dir)
    async with AsyncSessionLocal() as session:
        try:
            await _guard(session)
            company_ids: dict[str, int] = {}
            for row in prepared["companies"]:
                created = await crm.create_company(session, _company_payload(row))
                company_ids[row["name"]] = created.id
            project_ids: dict[str, int] = {}
            for row in prepared["projects"]:
                created = await crm.create_project(session, _project_payload(row))
                project_ids[row["name"]] = created.id
            person_ids: dict[str, int] = {}
            for row in prepared["people"]:
                created = await crm.create_person(session, _person_payload(row))
                person_ids[row["full_name"]] = created.id
            for row in prepared["relationships"]:
                if row["relationship"] == "company_project":
                    await crm.link_company_project(
                        session,
                        company_id=company_ids[row["from_name"]],
                        project_id=project_ids[row["to_name"]],
                        company=None,
                        project=None,
                        relationship_type=_blank(row["relationship_type"]),
                        notes=_blank(row["notes"]),
                    )
                elif row["relationship"] == "company_person":
                    await crm.link_company_person(
                        session,
                        company_id=company_ids[row["from_name"]],
                        person_id=person_ids[row["to_name"]],
                        company=None,
                        person=None,
                        job_title=_blank(row["job_title_or_role"]),
                        department=None,
                        relationship_type=_blank(row["relationship_type"]),
                        is_current=row["is_current"] == "true",
                        start_date=None,
                        end_date=None,
                        notes=_blank(row["notes"]),
                    )
                elif row["relationship"] == "project_person":
                    await crm.link_project_person(
                        session,
                        project_id=project_ids[row["from_name"]],
                        person_id=person_ids[row["to_name"]],
                        project=None,
                        person=None,
                        role=_blank(row["job_title_or_role"]),
                        notes=_blank(row["notes"]),
                    )
                else:
                    raise RuntimeError(f"Unknown relationship {row['relationship']}")
            await _verify(session, prepared)
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    print("committed")
    print("excluded Cere Network and project:", prepared["excluded_project"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("preview_dir", type=Path)
    args = parser.parse_args()
    try:
        asyncio.run(import_preview(args.preview_dir))
    except Exception as exc:
        print(f"IMPORT FAILED AND ROLLED BACK: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()

"""Shared CRM tags. Removing a tag link does not erase provenance."""

from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.crm_foundation import CrmCompany, CrmPerson, CrmProject
from app.models.crm_tags import CrmCompanyTag, CrmPersonTag, CrmProjectTag, CrmTag

_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_SLUG = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
_CASE_RE = re.compile(
    r"case[\s_-]*stud(?:y|ies)|portfolio|testimonial|featured[\s_-]*projects|"
    r"(?:^|[/\s])clients(?:[/\s]|$)|our-clients|our-work|customer[\s_-]*stories|customer[\s_-]*story",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_DISCOVERY_KEYS = {
    "source",
    "source_url",
    "source_file",
    "discovered_via",
    "case_study_url",
    "agency_attribution",
    "source_type",
    "label",
    "url",
}
_ASSOCIATION_KEYS = {
    "source_company",
    "company",
    "company_name",
    "employer",
    "employment_status",
    "delivery_shape",
}
OTHER_COMPANIES_CASE_SLUG = "from_other_companies_cases"
OTHER_COMPANIES_CASE_NAME = "From Other Companies' Cases"
_LINKS = {
    "company": (CrmCompany, CrmCompanyTag, CrmCompanyTag.company_id),
    "person": (CrmPerson, CrmPersonTag, CrmPersonTag.person_id),
    "project": (CrmProject, CrmProjectTag, CrmProjectTag.project_id),
}


def normalize_tag_name(name: str) -> str:
    text = " ".join((name or "").split()).casefold()
    if not text or len(text) > 128:
        raise HTTPException(status_code=422, detail="Tag name is required")
    return text


def _color(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    if not _COLOR.match(value.strip()):
        raise HTTPException(status_code=422, detail="Color must be a hex value like #1f6f54")
    return value.strip()


def tag_out(session: Session, tag: CrmTag, *, with_counts: bool = False) -> dict:
    payload = {
        "id": tag.id,
        "name": tag.name,
        "slug": tag.slug,
        "color": tag.color,
        "description": tag.description,
        "tag_type": tag.tag_type,
        "is_system": tag.is_system,
        "company_count": 0,
        "person_count": 0,
        "project_count": 0,
    }
    if with_counts:
        payload["company_count"] = session.scalar(select(func.count()).select_from(CrmCompanyTag).where(CrmCompanyTag.tag_id == tag.id)) or 0
        payload["person_count"] = session.scalar(select(func.count()).select_from(CrmPersonTag).where(CrmPersonTag.tag_id == tag.id)) or 0
        payload["project_count"] = session.scalar(select(func.count()).select_from(CrmProjectTag).where(CrmProjectTag.tag_id == tag.id)) or 0
    return payload


def list_tags(session: Session, search: str | None = None) -> list[dict]:
    statement = select(CrmTag).order_by(CrmTag.is_system.desc(), CrmTag.name.asc())
    if search and search.strip():
        needle = normalize_tag_name(search)
        slug_needle = re.sub(r"[^a-z0-9]+", "_", needle).strip("_")
        filters = [CrmTag.normalized_name.contains(needle)]
        if slug_needle:
            filters.append(CrmTag.slug.contains(slug_needle))
        statement = statement.where(or_(*filters))
    return [tag_out(session, tag, with_counts=True) for tag in session.scalars(statement).all()]


def get_tag(session: Session, tag_id: int) -> CrmTag:
    tag = session.get(CrmTag, tag_id)
    if tag is None:
        raise HTTPException(status_code=404, detail="Tag not found")
    return tag


def _slug(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    slug = str(value).strip().casefold()
    if not _SLUG.match(slug) or len(slug) > 128:
        raise HTTPException(status_code=422, detail="Tag slug must use lowercase letters, numbers, and underscores")
    return slug


def create_tag(
    session: Session,
    *,
    name: str,
    color: str | None,
    description: str | None,
    tag_type: str | None,
    is_system: bool = False,
    slug: str | None = None,
) -> CrmTag:
    normalized = normalize_tag_name(name)
    slug_value = _slug(slug)
    existing = session.scalar(select(CrmTag).where(CrmTag.normalized_name == normalized))
    if existing is not None:
        changed = False
        if is_system and not existing.is_system:
            existing.is_system = True
            changed = True
        if slug_value and not existing.slug:
            existing.slug = slug_value
            changed = True
        if changed:
            session.flush()
        return existing
    tag = CrmTag(
        name=" ".join(name.split()),
        normalized_name=normalized,
        slug=slug_value,
        color=_color(color),
        description=(description or "").strip() or None,
        tag_type=(tag_type or "").strip() or None,
        is_system=is_system,
    )
    try:
        with session.begin_nested():
            session.add(tag)
            session.flush()
    except IntegrityError:
        clauses = [CrmTag.normalized_name == normalized]
        if slug_value:
            clauses.append(CrmTag.slug == slug_value)
        found = session.scalar(select(CrmTag).where(or_(*clauses)))
        if found is None:
            raise
        return found
    return tag


def update_tag(session: Session, tag_id: int, *, name: str | None, color: str | None, description: str | None, tag_type: str | None) -> CrmTag:
    tag = get_tag(session, tag_id)
    if name is not None and name.strip():
        if tag.is_system and normalize_tag_name(name) != tag.normalized_name:
            raise HTTPException(status_code=409, detail="A system tag keeps its name")
        tag.name = " ".join(name.split())
        tag.normalized_name = normalize_tag_name(name)
    if color is not None:
        tag.color = _color(color)
    if description is not None:
        tag.description = description.strip() or None
    if tag_type is not None:
        tag.tag_type = tag_type.strip() or None
    try:
        session.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="A tag with that name already exists") from exc
    return tag


def delete_tag(session: Session, tag_id: int) -> None:
    tag = get_tag(session, tag_id)
    if tag.is_system:
        raise HTTPException(status_code=409, detail="System tags stay in the catalog")
    session.delete(tag)
    session.flush()


def _attach(session: Session, kind: str, tag: CrmTag, entity_id: int, source: str) -> None:
    model, link_model, entity_column = _LINKS[kind]
    if session.get(model, entity_id) is None:
        raise HTTPException(status_code=404, detail=f"{kind} {entity_id} was not found")
    existing = session.scalar(select(link_model).where(entity_column == entity_id, link_model.tag_id == tag.id))
    if existing is not None:
        return
    link = link_model(tag_id=tag.id, source=source[:64] or "user", **{entity_column.key: entity_id})
    try:
        with session.begin_nested():
            session.add(link)
            session.flush()
    except IntegrityError:
        return


def assign_tag(session: Session, tag_id: int, *, companies: list[int], people: list[int], projects: list[int], source: str = "user") -> dict:
    tag = get_tag(session, tag_id)
    for entity_id in companies:
        _attach(session, "company", tag, entity_id, source)
    for entity_id in people:
        _attach(session, "person", tag, entity_id, source)
    for entity_id in projects:
        _attach(session, "project", tag, entity_id, source)
    return tag_out(session, tag, with_counts=True)


def remove_tag(session: Session, kind: str, entity_id: int, tag_id: int) -> None:
    _model, link_model, entity_column = _LINKS[kind]
    link = session.scalar(select(link_model).where(entity_column == entity_id, link_model.tag_id == tag_id))
    if link is not None:
        session.delete(link)
        session.flush()


def entity_tag_clause(entity_column, link_model, link_entity_column, tag_ids: list[int], match: str):
    if not tag_ids:
        return None
    if match == "all":
        matching = (
            select(link_entity_column)
            .where(link_model.tag_id.in_(tag_ids))
            .group_by(link_entity_column)
            .having(func.count(func.distinct(link_model.tag_id)) == len(set(tag_ids)))
        )
    else:
        matching = select(link_entity_column).where(link_model.tag_id.in_(tag_ids)).distinct()
    return entity_column.in_(matching)


def is_cleveroad_origin(provenance: str | None, custom_fields: str | None, source: str | None) -> bool:
    return "cleveroad" in " ".join(part or "" for part in (provenance, custom_fields, source)).casefold()


def _host(value: str | None) -> str | None:
    if not value or not str(value).strip():
        return None
    text = str(value).strip().rstrip(".,)")
    if "://" not in text:
        if " " in text and "://" not in text:
            return None
        text = "https://" + text.lstrip("/")
    host = urlparse(text).hostname
    if not host:
        return None
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    return host or None


def _discovery_strings(raw: str | None) -> list[str]:
    if not raw or not str(raw).strip():
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    found: list[str] = []

    def walk(value: object, key: str | None) -> None:
        if isinstance(value, dict):
            for child_key, child in value.items():
                if child_key in _ASSOCIATION_KEYS and not isinstance(child, (dict, list)):
                    continue
                walk(child, child_key)
            return
        if isinstance(value, list):
            for child in value:
                walk(child, key)
            return
        if isinstance(value, str) and value.strip() and key in _DISCOVERY_KEYS:
            found.append(value)

    walk(data, None)
    return found


def _matches_other_company_case(text: str, own_host: str | None) -> bool:
    if not text or not _CASE_RE.search(text) or "cleveroad" in text.casefold():
        return False
    urls = [item.rstrip(".,)") for item in _URL_RE.findall(text)]
    if not urls:
        return True
    for url in urls:
        if not _CASE_RE.search(url):
            continue
        host = _host(url)
        if host is None or "cleveroad" in host:
            continue
        if own_host and (host == own_host or host.endswith("." + own_host)):
            continue
        return True
    return False


def is_other_companies_case_origin(
    provenance: str | None,
    custom_fields: str | None,
    source: str | None,
    sources: str | None = None,
    own_website: str | None = None,
) -> bool:
    """True when this record's own discovery evidence is another company's case study.

    Company association fields, including ``source_company``, are ignored.
    A Cleveroad portfolio URL does not qualify. A case-study URL on the
    record's own website does not qualify.
    """
    own_host = _host(own_website)
    texts = [source or "", *_discovery_strings(provenance), *_discovery_strings(sources), *_discovery_strings(custom_fields)]
    return any(_matches_other_company_case(text, own_host) for text in texts)


def ensure_cleveroad_tag(session: Session) -> CrmTag:
    return create_tag(
        session,
        name="Cleveroad",
        color="#1f6f54",
        description="Records imported from Cleveroad research",
        tag_type="source",
        is_system=True,
    )


def ensure_other_companies_case_tag(session: Session) -> CrmTag:
    found = session.scalar(select(CrmTag).where(CrmTag.slug == OTHER_COMPANIES_CASE_SLUG))
    if found is not None:
        return found
    return create_tag(
        session,
        name=OTHER_COMPANIES_CASE_NAME,
        color="#3d6f8f",
        description="Records discovered through case studies, portfolios, client projects, or testimonials published by companies other than Cleveroad",
        tag_type="source",
        is_system=True,
        slug=OTHER_COMPANIES_CASE_SLUG,
    )


def _assign_one(session: Session, tag: CrmTag, kind: str, entity_id: int) -> None:
    companies: list[int] = []
    people: list[int] = []
    projects: list[int] = []
    if kind == "company":
        companies = [entity_id]
    elif kind == "person":
        people = [entity_id]
    elif kind == "project":
        projects = [entity_id]
    assign_tag(session, tag.id, companies=companies, people=people, projects=projects, source="import")


def apply_record_source_tags(session: Session, kind: str, entity_id: int) -> None:
    """Attach source tags from this record's discovery fields. Does not remove tags."""
    model, _link_model, _column = _LINKS[kind]
    row = session.get(model, entity_id)
    if row is None:
        return
    provenance = row.provenance_json
    custom = row.custom_fields_json
    source = row.source
    sources = row.sources_json
    website = getattr(row, "website", None)
    if is_cleveroad_origin(provenance, custom, source):
        _assign_one(session, ensure_cleveroad_tag(session), kind, entity_id)
    if is_other_companies_case_origin(provenance, custom, source, sources, website):
        _assign_one(session, ensure_other_companies_case_tag(session), kind, entity_id)


def backfill_cleveroad(session: Session) -> CrmTag:
    tag = ensure_cleveroad_tag(session)
    companies = [row.id for row in session.scalars(select(CrmCompany)).all() if is_cleveroad_origin(row.provenance_json, row.custom_fields_json, row.source)]
    people = [row.id for row in session.scalars(select(CrmPerson)).all() if is_cleveroad_origin(row.provenance_json, row.custom_fields_json, row.source)]
    projects = [row.id for row in session.scalars(select(CrmProject)).all() if is_cleveroad_origin(row.provenance_json, row.custom_fields_json, row.source)]
    assign_tag(session, tag.id, companies=companies, people=people, projects=projects, source="import")
    return tag


def backfill_other_companies_cases(session: Session) -> CrmTag:
    tag = ensure_other_companies_case_tag(session)
    companies = [
        row.id
        for row in session.scalars(select(CrmCompany)).all()
        if is_other_companies_case_origin(row.provenance_json, row.custom_fields_json, row.source, row.sources_json, row.website)
    ]
    people = [
        row.id
        for row in session.scalars(select(CrmPerson)).all()
        if is_other_companies_case_origin(row.provenance_json, row.custom_fields_json, row.source, row.sources_json, None)
    ]
    projects = [
        row.id
        for row in session.scalars(select(CrmProject)).all()
        if is_other_companies_case_origin(row.provenance_json, row.custom_fields_json, row.source, row.sources_json, row.website)
    ]
    assign_tag(session, tag.id, companies=companies, people=people, projects=projects, source="import")
    return tag

import pytest
from httpx import AsyncClient


async def test_tags_are_unique_assignable_and_filterable(async_client: AsyncClient):
    created = await async_client.post("/api/v1/crm/tags", json={"name": "Fintech", "color": "#2255aa", "description": "Finance"})
    assert created.status_code == 201, created.text
    again = await async_client.post("/api/v1/crm/tags", json={"name": " fintech "})
    assert again.status_code == 201
    assert again.json()["id"] == created.json()["id"]
    tag_id = created.json()["id"]

    company = await async_client.post("/api/v1/crm/companies", json={"name": "Tagged Co"})
    person = await async_client.post("/api/v1/crm/people", json={"full_name": "Tagged Person"})
    project = await async_client.post("/api/v1/crm/projects", json={"name": "Tagged Project"})
    other = await async_client.post("/api/v1/crm/companies", json={"name": "Other Co"})
    assigned = await async_client.post(
        f"/api/v1/crm/tags/{tag_id}/assign",
        json={"company_ids": [company.json()["id"]], "person_ids": [person.json()["id"]], "project_ids": [project.json()["id"]]},
    )
    assert assigned.status_code == 200
    repeat = await async_client.post(f"/api/v1/crm/tags/{tag_id}/assign", json={"company_ids": [company.json()["id"]]})
    assert repeat.json()["company_count"] == 1

    second = await async_client.post("/api/v1/crm/tags", json={"name": "AI", "color": "#883399"})
    await async_client.post(f"/api/v1/crm/tags/{second.json()['id']}/assign", json={"company_ids": [company.json()["id"], other.json()["id"]]})

    any_match = await async_client.get(f"/api/v1/crm/companies?tag_id={tag_id}&tag_id={second.json()['id']}&tag_match=any&page_size=10")
    any_ids = [item["id"] for item in any_match.json()["items"]]
    assert company.json()["id"] in any_ids
    assert other.json()["id"] in any_ids
    assert len(any_ids) == len(set(any_ids))

    all_match = await async_client.get(f"/api/v1/crm/companies?tag_id={tag_id}&tag_id={second.json()['id']}&tag_match=all")
    assert [item["id"] for item in all_match.json()["items"]] == [company.json()["id"]]

    people = await async_client.get(f"/api/v1/crm/people?tag_id={tag_id}")
    assert [item["id"] for item in people.json()["items"]] == [person.json()["id"]]
    projects = await async_client.get(f"/api/v1/crm/projects?tag_id={tag_id}")
    assert [item["id"] for item in projects.json()["items"]] == [project.json()["id"]]

    removed = await async_client.delete(f"/api/v1/crm/tags/companies/{company.json()['id']}/{tag_id}")
    assert removed.status_code == 204
    detail = await async_client.get(f"/api/v1/crm/companies/{company.json()['id']}")
    assert tag_id not in [tag["id"] for tag in detail.json()["tags"]]
    assert detail.json()["name"] == "Tagged Co"

    system = await async_client.post("/api/v1/crm/tags", json={"name": "Cleveroad"})
    # A user-created tag can be removed. The system flag is set by the import backfill.
    deleted = await async_client.delete(f"/api/v1/crm/tags/{second.json()['id']}")
    assert deleted.status_code == 204
    missing = await async_client.delete(f"/api/v1/crm/tags/{second.json()['id']}")
    assert missing.status_code == 404
    assert system.status_code == 201


def test_cleveroad_backfill_is_idempotent_and_keeps_provenance(db_session):
    from app.models.crm_foundation import CrmCompany
    from app.services.crm_tags import backfill_cleveroad, remove_tag

    company = CrmCompany(
        name="Kept",
        data_status="unconfirmed",
        identification_status="confirmed",
        general_email_status="not_found",
        provenance_json='{"name": {"source": "Cleveroad research 2026-11-18", "source_url": "", "checked_at": "2026-11-18", "confidence": "confirmed"}}',
    )
    plain = CrmCompany(name="Plain", data_status="unconfirmed", identification_status="anonymous", general_email_status="not_found")
    db_session.add_all([company, plain])
    db_session.commit()
    provenance = company.provenance_json
    tag = backfill_cleveroad(db_session)
    backfill_cleveroad(db_session)
    db_session.commit()
    assert tag.is_system is True
    assert len(company.tag_links) == 1
    assert plain.tag_links == []
    remove_tag(db_session, "company", company.id, tag.id)
    db_session.commit()
    db_session.refresh(company)
    assert company.tag_links == []
    assert company.provenance_json == provenance
    blocked = __import__("httpx").HTTPStatusError if False else None
    del blocked
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as raised:
        from app.services.crm_tags import delete_tag

        delete_tag(db_session, tag.id)
    assert raised.value.status_code == 409


def test_other_company_case_detector_uses_discovery_source():
    from app.services.crm_tags import OTHER_COMPANIES_CASE_SLUG, is_other_companies_case_origin

    assert OTHER_COMPANIES_CASE_SLUG == "from_other_companies_cases"
    assert is_other_companies_case_origin(None, None, "Softeq case study", None, "https://client.example")
    assert is_other_companies_case_origin(
        None,
        None,
        "Ciklum",
        '[{"label": "Ciklum", "url": "https://www.ciklum.com/case-studies/tui-france-mobile-app/"}]',
        "https://tui.example",
    )
    assert is_other_companies_case_origin(
        '{"name": {"source": "Netguru", "source_url": "https://www.netguru.com/clients/vinted-go", "checked_at": "2026-11-18", "confidence": "probable"}}',
        '{"source_company": "Vinted"}',
        "Netguru",
        None,
        None,
    )
    assert is_other_companies_case_origin(
        None,
        '{"source_file": "softeq_testimonials.csv"}',
        None,
        '[{"label": "Softeq", "url": "https://www.softeq.com/testimonials"}]',
        "https://client.example",
    )
    assert not is_other_companies_case_origin(
        '{"name": {"source": "Cleveroad research 2026-11-18", "source_url": "https://www.cleveroad.com/portfolio/quality-management-system/", "checked_at": "2026-11-18", "confidence": "confirmed"}}',
        '{"source_file": "cleveroad_clients_enriched.csv", "source_company": "Prime Path Medtech"}',
        "Cleveroad research 2026-11-18",
        '[{"label": "www.cleveroad.com", "url": "https://www.cleveroad.com/portfolio/quality-management-system/"}]',
        "https://www.primepathmedtech.com",
    )
    assert not is_other_companies_case_origin(None, '{"source_company": "Portfolio Systems"}', None, None, None)
    assert not is_other_companies_case_origin(
        None,
        None,
        "Company website",
        '[{"label": "own", "url": "https://own.example/portfolio"}]',
        "https://www.own.example",
    )


def test_other_company_case_backfill_does_not_follow_company_association(db_session):
    from app.models.crm_foundation import CrmCompany, CrmCompanyPerson, CrmCompanyProject, CrmPerson, CrmProject
    from app.services.crm_tags import OTHER_COMPANIES_CASE_NAME, OTHER_COMPANIES_CASE_SLUG, backfill_cleveroad, backfill_other_companies_cases

    clever = CrmCompany(
        name="Prime Path",
        website="https://prime.example",
        data_status="unconfirmed",
        identification_status="confirmed",
        general_email_status="not_found",
        source="Cleveroad research 2026-11-18",
        provenance_json='{"name": {"source": "Cleveroad research 2026-11-18", "source_url": "https://www.cleveroad.com/portfolio/quality-management-system/", "checked_at": "2026-11-18", "confidence": "confirmed"}}',
        sources_json='[{"label": "www.cleveroad.com", "url": "https://www.cleveroad.com/portfolio/quality-management-system/"}]',
    )
    discovered = CrmCompany(
        name="Widget Co",
        website="https://widget.example",
        data_status="unconfirmed",
        identification_status="probable",
        general_email_status="not_found",
        source="Softeq case study",
        sources_json='[{"label": "Softeq", "url": "https://www.softeq.com/featured_projects/widget"}]',
    )
    own_site = CrmCompany(
        name="Own Portfolio",
        website="https://own.example",
        data_status="unconfirmed",
        identification_status="anonymous",
        general_email_status="not_found",
        source="Company website",
        sources_json='[{"label": "own", "url": "https://own.example/portfolio"}]',
    )
    associated = CrmPerson(
        full_name="Linked Person",
        data_status="unconfirmed",
        primary_email_status="not_found",
        source="LinkedIn",
        custom_fields_json='{"source_company": "Widget Co"}',
    )
    discovered_person = CrmPerson(
        full_name="Case Person",
        data_status="unconfirmed",
        primary_email_status="not_found",
        source="Netguru",
        provenance_json='{"name": {"source": "Netguru", "source_url": "https://www.netguru.com/clients/widget", "checked_at": "2026-11-18", "confidence": "probable"}}',
        custom_fields_json='{"source_company": "Widget Co"}',
    )
    discovered_project = CrmProject(
        name="Widget Build",
        data_status="unconfirmed",
        identification_status="probable",
        source="Ciklum case study",
        sources_json='[{"label": "Ciklum", "url": "https://www.ciklum.com/case-studies/widget/"}]',
    )
    associated_project = CrmProject(name="Unsourced Build", data_status="unconfirmed", identification_status="anonymous")
    db_session.add_all([clever, discovered, own_site, associated, discovered_person, discovered_project, associated_project])
    db_session.commit()
    db_session.add_all(
        [
            CrmCompanyPerson(company_id=discovered.id, person_id=associated.id, dedupe_key=f"person-{associated.id}", is_current=True),
            CrmCompanyProject(company_id=discovered.id, project_id=associated_project.id, dedupe_key=f"project-{associated_project.id}"),
        ]
    )
    db_session.commit()

    clever_tag = backfill_cleveroad(db_session)
    tag = backfill_other_companies_cases(db_session)
    backfill_other_companies_cases(db_session)
    db_session.commit()

    assert tag.name == OTHER_COMPANIES_CASE_NAME
    assert tag.slug == OTHER_COMPANIES_CASE_SLUG
    assert tag.is_system is True
    assert tag.normalized_name == "from other companies' cases"

    def slugs(row):
        db_session.refresh(row)
        return sorted((link.tag.slug or link.tag.normalized_name) for link in row.tag_links)

    assert slugs(clever) == ["cleveroad"]
    assert slugs(discovered) == [OTHER_COMPANIES_CASE_SLUG]
    assert slugs(own_site) == []
    assert slugs(associated) == []
    assert slugs(discovered_person) == [OTHER_COMPANIES_CASE_SLUG]
    assert slugs(discovered_project) == [OTHER_COMPANIES_CASE_SLUG]
    assert slugs(associated_project) == []
    assert clever_tag.normalized_name == "cleveroad"
    assert len(discovered.tag_links) == 1


async def test_source_tags_are_applied_on_write_and_stay_searchable(async_client: AsyncClient):
    widget = await async_client.post(
        "/api/v1/crm/companies",
        json={
            "name": "Widget Co",
            "website": "https://widget.example",
            "source": "Softeq case study",
            "sources": [{"label": "Softeq", "url": "https://www.softeq.com/featured_projects/widget"}],
        },
    )
    assert widget.status_code == 201, widget.text
    widget_tags = widget.json()["tags"]
    assert [tag["slug"] for tag in widget_tags] == ["from_other_companies_cases"]
    assert widget_tags[0]["name"] == "From Other Companies' Cases"
    assert widget_tags[0]["is_system"] is True

    clever = await async_client.post(
        "/api/v1/crm/companies",
        json={
            "name": "Prime Path",
            "website": "https://prime.example",
            "source": "Cleveroad research 2026-11-18",
            "provenance": {
                "name": {
                    "source": "Cleveroad research 2026-11-18",
                    "source_url": "https://www.cleveroad.com/portfolio/quality-management-system/",
                    "checked_at": "2026-11-18",
                    "confidence": "confirmed",
                }
            },
            "sources": [{"label": "www.cleveroad.com", "url": "https://www.cleveroad.com/portfolio/quality-management-system/"}],
        },
    )
    assert clever.status_code == 201, clever.text
    assert [tag["name"] for tag in clever.json()["tags"]] == ["Cleveroad"]

    associated = await async_client.post(
        "/api/v1/crm/people",
        json={"full_name": "Linked Person", "source": "LinkedIn", "custom_fields": {"source_company": "Widget Co"}},
    )
    assert associated.json()["tags"] == []
    case_person = await async_client.post(
        "/api/v1/crm/people",
        json={
            "full_name": "Case Person",
            "source": "Netguru",
            "custom_fields": {"source_company": "Widget Co"},
            "provenance": {
                "name": {
                    "source": "Netguru",
                    "source_url": "https://www.netguru.com/clients/widget",
                    "checked_at": "2026-11-18",
                    "confidence": "probable",
                }
            },
        },
    )
    assert [tag["slug"] for tag in case_person.json()["tags"]] == ["from_other_companies_cases"]

    found = await async_client.get("/api/v1/crm/tags", params={"search": "from_other"})
    assert found.status_code == 200
    assert any(tag["slug"] == "from_other_companies_cases" for tag in found.json())
    blocked = await async_client.delete(f"/api/v1/crm/tags/{widget_tags[0]['id']}")
    assert blocked.status_code == 409

    renamed = await async_client.patch(f"/api/v1/crm/companies/{widget.json()['id']}", json={"notes": "keep the tag"})
    assert [tag["slug"] for tag in renamed.json()["tags"]] == ["from_other_companies_cases"]


async def test_tag_filters_combine_with_search_and_pagination(async_client: AsyncClient):
    alpha = (await async_client.post("/api/v1/crm/tags", json={"name": "Alpha Source"})).json()["id"]
    beta = (await async_client.post("/api/v1/crm/tags", json={"name": "Beta Source"})).json()["id"]
    names = ["North One", "North Two", "South Three"]
    company_ids = []
    for name in names:
        created = await async_client.post("/api/v1/crm/companies", json={"name": name})
        assert created.status_code == 201, created.text
        company_ids.append(created.json()["id"])
    await async_client.post(f"/api/v1/crm/tags/{alpha}/assign", json={"company_ids": company_ids[:2]})
    await async_client.post(f"/api/v1/crm/tags/{beta}/assign", json={"company_ids": [company_ids[1], company_ids[2]]})

    page1 = await async_client.get("/api/v1/crm/companies", params={"tag_id": alpha, "page": 1, "page_size": 1, "sort": "name", "direction": "asc"})
    assert page1.status_code == 200, page1.text
    body = page1.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert len(body["items"]) == 1
    assert alpha in [tag["id"] for tag in body["items"][0]["tags"]]
    page2 = await async_client.get("/api/v1/crm/companies", params={"tag_id": alpha, "page": 2, "page_size": 1, "sort": "name", "direction": "asc"})
    assert page2.json()["items"][0]["id"] != body["items"][0]["id"]
    assert {body["items"][0]["id"], page2.json()["items"][0]["id"]} == set(company_ids[:2])

    both = await async_client.get("/api/v1/crm/companies", params=[("tag_id", alpha), ("tag_id", beta), ("tag_match", "all")])
    assert [item["id"] for item in both.json()["items"]] == [company_ids[1]]
    named = await async_client.get("/api/v1/crm/companies", params={"tag_id": alpha, "search": "Two"})
    assert [item["id"] for item in named.json()["items"]] == [company_ids[1]]
    assert named.json()["total"] == 1

    people = []
    for name in ("Ada North", "Grace South"):
        created = await async_client.post("/api/v1/crm/people", json={"full_name": name})
        people.append(created.json()["id"])
    await async_client.post(f"/api/v1/crm/tags/{alpha}/assign", json={"person_ids": people})
    await async_client.post(f"/api/v1/crm/tags/{beta}/assign", json={"person_ids": [people[0]]})
    person_page = await async_client.get("/api/v1/crm/people", params={"tag_id": alpha, "page": 1, "page_size": 1, "search": "Ada"})
    assert person_page.json()["total"] == 1
    assert person_page.json()["items"][0]["id"] == people[0]
    assert {tag["id"] for tag in person_page.json()["items"][0]["tags"]} >= {alpha, beta}
    person_all = await async_client.get("/api/v1/crm/people", params=[("tag_id", alpha), ("tag_id", beta), ("tag_match", "all")])
    assert [item["id"] for item in person_all.json()["items"]] == [people[0]]

    projects = []
    for name in ("Pulse One", "Pulse Two", "Other Build"):
        created = await async_client.post("/api/v1/crm/projects", json={"name": name})
        projects.append(created.json()["id"])
    await async_client.post(f"/api/v1/crm/tags/{alpha}/assign", json={"project_ids": projects[:2]})
    await async_client.post(f"/api/v1/crm/tags/{beta}/assign", json={"project_ids": [projects[1]]})
    project_page = await async_client.get("/api/v1/crm/projects", params={"tag_id": alpha, "page": 2, "page_size": 1, "sort": "name", "search": "Pulse"})
    assert project_page.json()["total"] == 2
    assert len(project_page.json()["items"]) == 1
    assert alpha in [tag["id"] for tag in project_page.json()["items"][0]["tags"]]
    project_all = await async_client.get("/api/v1/crm/projects", params=[("tag_id", alpha), ("tag_id", beta), ("tag_match", "all"), ("search", "Pulse")])
    assert [item["id"] for item in project_all.json()["items"]] == [projects[1]]

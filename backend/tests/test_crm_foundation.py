import pytest
from httpx import AsyncClient

from app.core.crm_validation import normalize_emails, parse_email, parse_http_url


def test_email_format_is_not_treated_as_confirmation():
    assert parse_email("Ada@Example.com") == "ada@example.com"
    with pytest.raises(ValueError):
        parse_email("not-an-email")
    primary, extra = normalize_emails("Ada@Example.com", ["ada@example.com", "ops@example.com"])
    assert primary == "ada@example.com"
    assert extra == ["ops@example.com"]
    assert parse_http_url("https://example.com/about") == "https://example.com/about"
    with pytest.raises(ValueError):
        parse_http_url("example.com")


async def _lookup(client: AsyncClient, kind: str, name: str) -> int:
    response = await client.post("/api/v1/crm/lookups", json={"kind": kind, "name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_company_crud_search_filter_and_pagination(async_client: AsyncClient):
    industry = await _lookup(async_client, "industry", "Robotics")
    other = await _lookup(async_client, "industry", "Agriculture")
    company_type = await _lookup(async_client, "company_type", "Private Company")
    created = await async_client.post(
        "/api/v1/crm/companies",
        json={
            "name": "Northwind Labs",
            "website": "https://northwind.example",
            "description": "Builds lab software",
            "business_activity": "Laboratory automation",
            "industry_id": industry,
            "company_type_id": company_type,
            "country": "Germany",
            "city": "Berlin",
            "general_email": "hello@northwind.example",
            "source": "manual",
            "data_status": "unconfirmed",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["data_status"] == "unconfirmed"
    assert body["general_email"] == "hello@northwind.example"
    company_id = body["id"]

    updated = await async_client.patch(
        f"/api/v1/crm/companies/{company_id}",
        json={"city": "Hamburg", "data_status": "confirmed"},
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Hamburg"
    assert updated.json()["data_status"] == "confirmed"

    await async_client.post(
        "/api/v1/crm/companies",
        json={"name": "Southwind", "country": "Spain", "industry_id": other},
    )
    listed = await async_client.get(
        "/api/v1/crm/companies",
        params={"search": "Northwind", "country": "germany", "industry_id": industry, "page_size": 1, "sort": "name"},
    )
    assert listed.status_code == 200
    page = listed.json()
    assert page["total"] == 1
    assert page["items"][0]["name"] == "Northwind Labs"
    assert page["page_size"] == 1

    invalid = await async_client.post("/api/v1/crm/companies", json={"name": "Bad", "website": "northwind.example"})
    assert invalid.status_code == 422
    bad_email = await async_client.post("/api/v1/crm/companies", json={"name": "Bad", "general_email": "hello"})
    assert bad_email.status_code == 422

    deleted = await async_client.delete(f"/api/v1/crm/companies/{company_id}")
    assert deleted.status_code == 204
    missing = await async_client.get(f"/api/v1/crm/companies/{company_id}")
    assert missing.status_code == 404


async def test_project_and_person_crud(async_client: AsyncClient):
    status = await _lookup(async_client, "project_status", "Active")
    project_type = await _lookup(async_client, "project_type", "Product")
    project = await async_client.post(
        "/api/v1/crm/projects",
        json={
            "name": "Atlas",
            "description": "Mapping platform",
            "project_type_id": project_type,
            "status_id": status,
            "technologies": ["Python", "python", "PostgreSQL"],
            "website": "https://atlas.example",
        },
    )
    assert project.status_code == 201, project.text
    assert project.json()["technologies"] == ["Python", "PostgreSQL"]
    project_id = project.json()["id"]
    renamed = await async_client.patch(f"/api/v1/crm/projects/{project_id}", json={"name": "Atlas Maps"})
    assert renamed.json()["name"] == "Atlas Maps"

    person = await async_client.post(
        "/api/v1/crm/people",
        json={"first_name": "Ada", "last_name": "Lovelace", "primary_email": "Ada@Example.com", "job_title": "Engineer"},
    )
    assert person.status_code == 201, person.text
    assert person.json()["full_name"] == "Ada Lovelace"
    assert person.json()["primary_email"] == "ada@example.com"
    assert person.json()["data_status"] == "unconfirmed"
    person_id = person.json()["id"]
    found = await async_client.get("/api/v1/crm/people", params={"search": "ada@example.com"})
    assert found.json()["total"] == 1

    bad_url = await async_client.post("/api/v1/crm/people", json={"full_name": "Grace", "linkedin_url": "linkedin.com/in/grace"})
    assert bad_url.status_code == 422

    assert (await async_client.delete(f"/api/v1/crm/projects/{project_id}")).status_code == 204
    assert (await async_client.delete(f"/api/v1/crm/people/{person_id}")).status_code == 204


async def test_many_to_many_links_do_not_delete_records(async_client: AsyncClient):
    first = (await async_client.post("/api/v1/crm/companies", json={"name": "Alpha"})).json()["id"]
    second = (await async_client.post("/api/v1/crm/companies", json={"name": "Beta"})).json()["id"]
    person = (await async_client.post("/api/v1/crm/people", json={"full_name": "Grace Hopper"})).json()["id"]
    atlas = (await async_client.post("/api/v1/crm/projects", json={"name": "Atlas"})).json()["id"]
    borealis = (await async_client.post("/api/v1/crm/projects", json={"name": "Borealis"})).json()["id"]

    link_a = await async_client.post(
        f"/api/v1/crm/companies/{first}/people",
        json={"person_id": person, "job_title": "CTO", "department": "Product", "is_current": True},
    )
    link_b = await async_client.post(
        f"/api/v1/crm/companies/{second}/people",
        json={"person_id": person, "job_title": "Advisor", "relationship_type": "advisor"},
    )
    assert link_a.status_code == 201, link_a.text
    assert link_b.status_code == 201, link_b.text
    duplicate = await async_client.post(
        f"/api/v1/crm/companies/{first}/people",
        json={"person_id": person, "job_title": "CTO", "department": "Product"},
    )
    assert duplicate.status_code == 409

    proj_a = await async_client.post(f"/api/v1/crm/projects/{atlas}/people", json={"person_id": person, "role": "Lead"})
    proj_b = await async_client.post(f"/api/v1/crm/projects/{borealis}/people", json={"person_id": person, "role": "Reviewer"})
    assert proj_a.status_code == 201
    assert proj_b.status_code == 201
    assert (await async_client.post(f"/api/v1/crm/projects/{atlas}/people", json={"person_id": person, "role": "Lead"})).status_code == 409

    company_link = await async_client.post(
        f"/api/v1/crm/projects/{atlas}/companies",
        json={"company_id": first, "relationship_type": "owner"},
    )
    assert company_link.status_code == 201, company_link.text
    assert (
        await async_client.post(
            f"/api/v1/crm/projects/{atlas}/companies",
            json={"company_id": second, "relationship_type": "partner"},
        )
    ).status_code == 201
    assert (
        await async_client.post(
            f"/api/v1/crm/projects/{atlas}/companies",
            json={"company_id": first, "relationship_type": "owner"},
        )
    ).status_code == 409

    detail = (await async_client.get(f"/api/v1/crm/people/{person}")).json()
    assert len(detail["company_links"]) == 2
    assert len(detail["projects"]) == 2
    project = (await async_client.get(f"/api/v1/crm/projects/{atlas}")).json()
    assert len(project["company_links"]) == 2
    assert len(project["people"]) == 1

    removed = await async_client.delete(f"/api/v1/crm/companies/{first}/people/{link_a.json()['id']}")
    assert removed.status_code == 204
    assert (await async_client.get(f"/api/v1/crm/people/{person}")).status_code == 200
    assert (await async_client.get(f"/api/v1/crm/companies/{first}")).status_code == 200
    remaining = (await async_client.get(f"/api/v1/crm/people/{person}")).json()
    assert len(remaining["company_links"]) == 1
    assert remaining["company_links"][0]["company"]["name"] == "Beta"

    filtered = await async_client.get("/api/v1/crm/projects", params={"company_id": second})
    assert [item["name"] for item in filtered.json()["items"]] == ["Atlas"]
    people = await async_client.get("/api/v1/crm/people", params={"company_id": second, "job_title": "Advisor"})
    assert people.json()["total"] == 1


async def test_csv_import_export_and_lookups(async_client: AsyncClient):
    industry = await _lookup(async_client, "industry", "Fintech")
    created = await async_client.post(
        "/api/v1/crm/lookups",
        json={"kind": "industry", "name": "Fintech"},
    )
    assert created.status_code == 409
    disabled = await async_client.patch(f"/api/v1/crm/lookups/{industry}", json={"is_active": False})
    assert disabled.json()["is_active"] is False
    visible = await async_client.get("/api/v1/crm/lookups", params={"kind": "industry"})
    assert all(item["id"] != industry for item in visible.json())
    hidden = await async_client.get("/api/v1/crm/lookups", params={"kind": "industry", "include_inactive": True})
    assert any(item["id"] == industry for item in hidden.json())

    csv_text = (
        "name,website,industry,country,general_email,data_status,sources\n"
        "Imported Co,https://imported.example,Fintech,Poland,team@imported.example,confirmed,Site|https://imported.example\n"
        "Broken,notaurl,Fintech,Poland,bad-email,confirmed,\n"
    )
    imported = await async_client.post(
        "/api/v1/crm/companies/import/csv",
        files={"file": ("companies.csv", csv_text, "text/csv")},
    )
    assert imported.status_code == 200, imported.text
    result = imported.json()
    assert result["created"] == 0
    assert result["errors"]

    await async_client.patch(f"/api/v1/crm/lookups/{industry}", json={"is_active": True})
    imported = await async_client.post(
        "/api/v1/crm/companies/import/csv",
        files={"file": ("companies.csv", csv_text, "text/csv")},
    )
    result = imported.json()
    assert result["created"] == 1
    assert result["skipped"] == 1
    assert "email" in result["errors"][0]["message"].lower() or "url" in result["errors"][0]["message"].lower()

    exported = await async_client.get("/api/v1/crm/companies/export/csv", params={"search": "Imported"})
    assert exported.status_code == 200
    assert "Imported Co" in exported.text
    assert "team@imported.example" in exported.text

    people_csv = "first_name,last_name,primary_email,job_title,country\nAlan,Turing,alan@example.com,Researcher,UK\n"
    people = await async_client.post(
        "/api/v1/crm/people/import/csv",
        files={"file": ("people.csv", people_csv, "text/csv")},
    )
    assert people.json()["created"] == 1
    people_export = await async_client.get("/api/v1/crm/people/export/csv", params={"search": "Turing"})
    assert "alan@example.com" in people_export.text

    project_csv = "name,description,status,technologies\nPulse,Payments product,Active,Go; PostgreSQL\n"
    await _lookup(async_client, "project_status", "Active")
    projects = await async_client.post(
        "/api/v1/crm/projects/import/csv",
        files={"file": ("projects.csv", project_csv, "text/csv")},
    )
    assert projects.json()["created"] == 1, projects.text
    project_export = await async_client.get("/api/v1/crm/projects/export/csv", params={"search": "Pulse"})
    assert "Pulse" in project_export.text


async def test_identification_and_email_status_stay_separate(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/crm/companies",
        json={
            "name": "Identified Co",
            "general_email": "desk@identified.example",
            "general_email_status": "valid",
            "additional_emails": [{"email": "ops@identified.example", "status": "catch_all"}, "plain@identified.example"],
            "identification_status": "confirmed",
            "data_status": "unconfirmed",
            "provenance": {
                "general_email": {
                    "source": "Cleveroad research",
                    "source_url": "https://research.example/company",
                    "checked_at": "2026-11-18",
                    "confidence": "high",
                }
            },
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["identification_status"] == "confirmed"
    assert body["data_status"] == "unconfirmed"
    assert body["general_email_status"] == "valid"
    assert body["additional_emails"] == [
        {"email": "ops@identified.example", "status": "catch_all"},
        {"email": "plain@identified.example", "status": "unknown"},
    ]
    assert body["provenance"]["general_email"]["source_url"] == "https://research.example/company"
    assert body["provenance"]["general_email"]["checked_at"] == "2026-11-18"

    for status in ("probable", "anonymous", "not_a_client", "confirmed"):
        updated = await async_client.patch(
            f"/api/v1/crm/companies/{body['id']}",
            json={"identification_status": status},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["identification_status"] == status
        assert updated.json()["data_status"] == "unconfirmed"
        assert updated.json()["general_email_status"] == "valid"

    reviewed = await async_client.patch(f"/api/v1/crm/companies/{body['id']}", json={"data_status": "confirmed"})
    assert reviewed.json()["data_status"] == "confirmed"
    assert reviewed.json()["identification_status"] == "confirmed"

    for status in ("invalid", "unknown", "catch_all"):
        changed = await async_client.patch(
            f"/api/v1/crm/companies/{body['id']}",
            json={"general_email_status": status},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["general_email_status"] == status
        assert changed.json()["data_status"] == "confirmed"

    replaced = await async_client.patch(
        f"/api/v1/crm/companies/{body['id']}",
        json={"general_email": "new@identified.example"},
    )
    assert replaced.json()["general_email_status"] == "unknown"
    cleared = await async_client.patch(f"/api/v1/crm/companies/{body['id']}", json={"general_email": None})
    assert cleared.json()["general_email"] is None
    assert cleared.json()["general_email_status"] == "not_found"
    rejected = await async_client.patch(
        f"/api/v1/crm/companies/{body['id']}",
        json={"general_email": "again@identified.example", "general_email_status": "not_found"},
    )
    assert rejected.status_code == 422
    missing = await async_client.post(
        "/api/v1/crm/companies",
        json={"name": "No Address", "general_email_status": "valid"},
    )
    assert missing.status_code == 422
    bad_identification = await async_client.post("/api/v1/crm/companies", json={"name": "Bad status", "identification_status": "client"})
    assert bad_identification.status_code == 422
    bad_provenance = await async_client.post(
        "/api/v1/crm/companies",
        json={"name": "Bad provenance", "provenance": {"website": {"note": "extra"}}},
    )
    assert bad_provenance.status_code == 422

    blank = await async_client.post("/api/v1/crm/companies", json={"name": "Blank mail"})
    assert blank.json()["identification_status"] == "anonymous"
    assert blank.json()["data_status"] == "unconfirmed"
    assert blank.json()["general_email_status"] == "not_found"

    await async_client.patch(f"/api/v1/crm/companies/{body['id']}", json={"identification_status": "not_a_client"})
    listed = await async_client.get("/api/v1/crm/companies", params={"identification_status": "not_a_client"})
    assert [item["name"] for item in listed.json()["items"]] == ["Identified Co"]
    assert (await async_client.get("/api/v1/crm/companies", params={"identification_status": "maybe"})).status_code == 422

    project = await async_client.post(
        "/api/v1/crm/projects",
        json={"name": "Named product", "identification_status": "probable", "data_status": "unconfirmed"},
    )
    assert project.status_code == 201, project.text
    assert project.json()["identification_status"] == "probable"
    assert project.json()["data_status"] == "unconfirmed"
    project_filter = await async_client.get("/api/v1/crm/projects", params={"identification_status": "probable"})
    assert [item["name"] for item in project_filter.json()["items"]] == ["Named product"]

    person = await async_client.post(
        "/api/v1/crm/people",
        json={"full_name": "Ada Lovelace", "primary_email": "ada@example.com", "primary_email_status": "invalid"},
    )
    assert person.status_code == 201, person.text
    assert person.json()["primary_email_status"] == "invalid"
    assert person.json()["data_status"] == "unconfirmed"
    assert "identification_status" not in person.json()
    for status in ("valid", "invalid", "catch_all", "unknown"):
        changed = await async_client.patch(f"/api/v1/crm/people/{person.json()['id']}", json={"primary_email_status": status})
        assert changed.json()["primary_email_status"] == status
    absent = await async_client.post("/api/v1/crm/people", json={"full_name": "No Inbox"})
    assert absent.json()["primary_email_status"] == "not_found"


async def test_dashboard_counts_live_records(async_client: AsyncClient):
    await async_client.post("/api/v1/crm/companies", json={"name": "Dash Co", "data_status": "confirmed"})
    await async_client.post("/api/v1/crm/projects", json={"name": "Dash Project"})
    await async_client.post("/api/v1/crm/people", json={"full_name": "Dash Person"})
    dashboard = await async_client.get("/api/v1/crm/dashboard")
    assert dashboard.status_code == 200
    body = dashboard.json()
    assert body["companies"] >= 1
    assert body["projects"] >= 1
    assert body["people"] >= 1
    assert body["confirmed"] >= 1
    assert any(item["name"] == "Dash Co" for item in body["recent_companies"])

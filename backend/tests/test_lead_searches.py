import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base


@pytest.fixture
def lead_search_sync_db(monkeypatch):
    """In-memory sync DB for query planning in API tests (avoids production SessionLocal)."""
    import app.models  # noqa: F401 — register metadata

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr("app.services.lead_searches.SessionLocal", Session)


@pytest.mark.asyncio
async def test_lead_search_crud_and_duplicate(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/lead-searches",
        json={
            "name": "Ukraine IT Agencies",
            "description": "Small software agencies in Ukraine with case studies.",
            "config": {
                "target_countries": ["ukraine"],
                "max_agencies": 3,
                "seed_mode": "manual_only",
                "source_types": ["agency_case_study"],
            },
        },
    )
    assert created.status_code == 201
    profile = created.json()
    pid = profile["id"]
    assert profile["name"] == "Ukraine IT Agencies"
    assert profile["config"]["target_countries"] == ["ukraine"]

    listed = await async_client.get("/api/v1/lead-searches")
    assert listed.status_code == 200
    assert any(p["id"] == pid for p in listed.json())

    updated = await async_client.put(
        f"/api/v1/lead-searches/{pid}",
        json={"name": "UA Agencies", "config": {"max_agencies": 5, "target_countries": ["ukraine"]}},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "UA Agencies"
    assert updated.json()["config"]["max_agencies"] == 5

    dup = await async_client.post(f"/api/v1/lead-searches/{pid}/duplicate")
    assert dup.status_code == 201
    assert dup.json()["id"] != pid
    assert "copy" in dup.json()["name"].lower()

    deleted = await async_client.delete(f"/api/v1/lead-searches/{dup.json()['id']}")
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_plan_queries_preview(async_client: AsyncClient, lead_search_sync_db):
    r = await async_client.post(
        "/api/v1/lead-searches/plan-queries",
        json={
            "description": "German SaaS development agencies with portfolios.",
            "config": {"target_countries": ["germany"], "industry": "SaaS"},
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["planner"]
    assert len(body["queries"]) >= 2
    assert all("text" in q for q in body["queries"])


@pytest.mark.asyncio
async def test_run_profile_links_job(async_client: AsyncClient, monkeypatch, lead_search_sync_db):
    created = await async_client.post(
        "/api/v1/lead-searches",
        json={
            "name": "Manual seeds",
            "description": "Test run",
            "config": {
                "seed_mode": "manual_only",
                "seed_urls": ["https://example-agency.test"],
                "target_countries": ["germany"],
            },
        },
    )
    pid = created.json()["id"]

    class FakeTask:
        id = "fake-task-id"

        @staticmethod
        def delay(job_id):
            return FakeTask()

    monkeypatch.setattr("app.services.discovery_jobs.run_discovery_job_task", FakeTask)

    run = await async_client.post(f"/api/v1/lead-searches/{pid}/run", json={"auto_start": True})
    assert run.status_code == 200
    job = run.json()
    assert job["lead_search_profile_id"] == pid
    assert job["lead_search_profile_name"] == "Manual seeds"
    assert job["config"].get("seed_mode") == "manual_only"
    assert job["config"].get("generated_queries")

    jobs = await async_client.get(f"/api/v1/lead-searches/{pid}/jobs")
    assert jobs.status_code == 200
    assert jobs.json()["total"] >= 1
    assert all(j["lead_search_profile_id"] == pid for j in jobs.json()["items"])


@pytest.mark.asyncio
async def test_countries_endpoint(async_client: AsyncClient):
    r = await async_client.get("/api/v1/lead-searches/countries")
    assert r.status_code == 200
    ids = {c["id"] for c in r.json()}
    assert "ukraine" in ids
    assert "united_states" in ids

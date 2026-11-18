import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base


@pytest.fixture
def people_search_sync_db(monkeypatch):
    import app.models  # noqa: F401

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr("app.services.people_search.SessionLocal", Session)
    monkeypatch.setattr("app.services.people_search_profiles.SessionLocal", Session)
    monkeypatch.setattr("app.people_search.factory.SessionLocal", Session)


@pytest.mark.asyncio
async def test_people_search_saved_search_crud(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/people-search/saved-searches",
        json={
            "name": "Germany SaaS leaders",
            "description": "Founders and CTOs",
            "config": {
                "query_text": "B2B SaaS founders in Germany",
                "providers": ["prospeo"],
                "target_roles": ["founder", "cto"],
                "countries": ["Germany"],
            },
        },
    )
    assert created.status_code == 201
    pid = created.json()["id"]

    listed = await async_client.get("/api/v1/people-search/saved-searches")
    assert listed.status_code == 200
    assert any(p["id"] == pid for p in listed.json())

    dup = await async_client.post(f"/api/v1/people-search/saved-searches/{pid}/duplicate")
    assert dup.status_code == 201
    assert dup.json()["id"] != pid

    deleted = await async_client.delete(f"/api/v1/people-search/saved-searches/{dup.json()['id']}")
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_run_saved_search_requires_confirm(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/people-search/saved-searches",
        json={
            "name": "Run test",
            "description": "",
            "config": {"query_text": "CTOs in Germany", "providers": ["prospeo"]},
        },
    )
    pid = created.json()["id"]
    denied = await async_client.post(f"/api/v1/people-search/saved-searches/{pid}/run", json={"auto_start": False})
    assert denied.status_code == 400


@pytest.mark.asyncio
async def test_multiple_jobs_snapshot(async_client: AsyncClient, monkeypatch):
    monkeypatch.setenv("POMLEAD_MOCK_PROVIDERS", "1")

    created = await async_client.post(
        "/api/v1/people-search/saved-searches",
        json={
            "name": "Snapshot test",
            "description": "",
            "config": {"query_text": "CTOs in Germany", "providers": ["prospeo"], "countries": ["Germany"]},
        },
    )
    pid = created.json()["id"]

    run1 = await async_client.post(
        f"/api/v1/people-search/saved-searches/{pid}/run",
        json={"auto_start": True, "confirm_providers": True},
    )
    assert run1.status_code == 200
    job1 = run1.json()
    assert job1["people_search_profile_id"] == pid
    snap1 = job1["config"].get("saved_search_snapshot") or job1["config"]

    await async_client.put(
        f"/api/v1/people-search/saved-searches/{pid}",
        json={"config": {"query_text": "Founders in France", "providers": ["prospeo"], "countries": ["France"]}},
    )

    run2 = await async_client.post(
        f"/api/v1/people-search/saved-searches/{pid}/run",
        json={"auto_start": True, "confirm_providers": True},
    )
    job2 = run2.json()
    snap2 = job2["config"].get("saved_search_snapshot") or job2["config"]
    assert snap1["query_text"] != snap2["query_text"]
    assert job1["config"]["query_text"] == snap1["query_text"]

    hist = await async_client.get(f"/api/v1/people-search/saved-searches/{pid}/jobs")
    assert hist.json()["total"] >= 2


@pytest.mark.asyncio
async def test_job_progress_fields(async_client: AsyncClient, monkeypatch):
    monkeypatch.setenv("POMLEAD_MOCK_PROVIDERS", "1")
    r = await async_client.post(
        "/api/v1/people-search/jobs",
        json={"query_text": "CTOs in Germany", "providers": ["prospeo"], "auto_start": True},
    )
    assert r.status_code == 201
    body = r.json()
    assert "progress" in body
    assert body["progress"]["current_stage"] in ("completed", "queued", "running", "initializing", "planning", "searching")
    assert body["status"] in ("completed", "pending", "queued", "running")


@pytest.mark.asyncio
async def test_lead_search_profile_two_unchanged(async_client: AsyncClient):
    """Lead Finder saved search id 2 must remain if present (Ukraine companies)."""
    listed = await async_client.get("/api/v1/lead-searches")
    assert listed.status_code == 200
    rows = listed.json()
    p2 = next((p for p in rows if p["id"] == 2), None)
    if p2 is not None:
        assert p2["name"] == "Leads from Ukraine companies"

"""Saved Search ownership: only explicit API actions may create profiles."""

from __future__ import annotations

import pytest

from tests.test_lead_searches import lead_search_sync_db  # noqa: F401 — fixture


@pytest.mark.asyncio
async def test_run_saved_search_does_not_create_another_profile(
    async_client, monkeypatch, lead_search_sync_db
):
    create = await async_client.post(
        "/api/v1/lead-searches",
        json={
            "name": "Ownership test search",
            "description": "Find SaaS companies in Germany",
            "config": {"target_countries": ["germany"], "seed_urls": [], "seed_mode": "web_and_manual"},
        },
    )
    assert create.status_code == 201
    pid = create.json()["id"]

    listed_before = await async_client.get("/api/v1/lead-searches")
    ids_before = {p["id"] for p in listed_before.json()}

    class FakeTask:
        id = "fake-task"

        @staticmethod
        def delay(job_id):
            return FakeTask()

    monkeypatch.setattr("app.services.discovery_jobs.run_discovery_job_task", FakeTask)

    for _ in range(2):
        run = await async_client.post(f"/api/v1/lead-searches/{pid}/run", json={"auto_start": True})
        assert run.status_code == 200
        assert run.json()["lead_search_profile_id"] == pid

    listed_after = await async_client.get("/api/v1/lead-searches")
    ids_after = {p["id"] for p in listed_after.json()}
    assert ids_after == ids_before


@pytest.mark.asyncio
async def test_plan_queries_does_not_create_profile(async_client, lead_search_sync_db):
    listed_before = await async_client.get("/api/v1/lead-searches")
    ids_before = {p["id"] for p in listed_before.json()}

    plan = await async_client.post(
        "/api/v1/lead-searches/plan-queries",
        json={
            "description": "Agency case studies in Ukraine",
            "config": {"target_countries": ["ukraine"], "seed_urls": []},
        },
    )
    assert plan.status_code == 200

    listed_after = await async_client.get("/api/v1/lead-searches")
    ids_after = {p["id"] for p in listed_after.json()}
    assert ids_after == ids_before


def test_orchestrator_does_not_import_profile_factory():
    import app.discovery.agent.orchestrator as orch

    source = open(orch.__file__).read()
    assert "LeadSearchProfile(" not in source
    assert "new_lead_search_profile" not in source


def test_only_factory_creates_profile_rows():
    """Static guard: LeadSearchProfile(...) only in user-initiated factory (and tests)."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app"
    allowed = {
        root / "services" / "lead_search_profile_factory.py",
    }
    skip_dirs = {"models", "app"}
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        if path in allowed or path.parts[-2] in skip_dirs:
            continue
        text = path.read_text()
        if "LeadSearchProfile(" in text:
            offenders.append(str(path.relative_to(root.parent)))
    assert offenders == [], f"Unexpected LeadSearchProfile() construction: {offenders}"

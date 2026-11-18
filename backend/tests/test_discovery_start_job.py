"""Discovery job Celery enqueue ordering and stale-queue recovery."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.core.enums import DiscoveryJobStatus
from app.models import DiscoveryJob
from app.services import discovery_jobs


@pytest.mark.asyncio
async def test_start_job_commits_before_celery_delay(monkeypatch):
    order: list[str] = []
    job = DiscoveryJob(
        id=7,
        name="Race test",
        status=DiscoveryJobStatus.PENDING.value,
        search_query="x",
        progress_percent=0,
        agencies_found=0,
        case_studies_found=0,
        customers_found=0,
        companies_found=0,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    session = AsyncMock()
    session.get = AsyncMock(return_value=job)
    session.flush = AsyncMock(side_effect=lambda: order.append("flush"))
    session.commit = AsyncMock(side_effect=lambda: order.append("commit"))
    session.refresh = AsyncMock(side_effect=lambda _obj: order.append("refresh"))

    class FakeAsyncResult:
        id = "task-id-123"

    def fake_delay(job_id: int):
        order.append("delay")
        assert job_id == 7
        return FakeAsyncResult()

    monkeypatch.setattr(discovery_jobs.run_discovery_job_task, "delay", fake_delay)

    out = await discovery_jobs.start_job(session, 7)

    assert out.status == DiscoveryJobStatus.QUEUED.value
    assert out.celery_task_id == "task-id-123"
    assert order.index("commit") < order.index("delay")
    assert session.commit.await_count >= 1


@pytest.mark.asyncio
async def test_start_job_enqueue_failure_marks_failed(monkeypatch):
    job = DiscoveryJob(
        id=8,
        name="Enqueue fail",
        status=DiscoveryJobStatus.PENDING.value,
        search_query="x",
    )
    session = AsyncMock()
    session.get = AsyncMock(return_value=job)
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    def boom(_job_id: int):
        raise ConnectionError("redis down")

    monkeypatch.setattr(discovery_jobs.run_discovery_job_task, "delay", boom)

    with pytest.raises(HTTPException) as exc:
        await discovery_jobs.start_job(session, 8)
    assert exc.value.status_code == 503
    assert job.status == DiscoveryJobStatus.FAILED.value
    assert "Failed to enqueue" in (job.error_message or "")


@pytest.mark.asyncio
async def test_stale_queued_job_can_restart(monkeypatch):
    job = DiscoveryJob(
        id=9,
        name="Stale",
        status=DiscoveryJobStatus.QUEUED.value,
        search_query="x",
        started_at=None,
        finished_at=None,
        progress_percent=0,
        agencies_found=0,
        case_studies_found=0,
        customers_found=0,
        companies_found=0,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    session = AsyncMock()
    session.get = AsyncMock(return_value=job)
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    monkeypatch.setattr(
        discovery_jobs.run_discovery_job_task,
        "delay",
        lambda _jid: MagicMock(id="retry-task"),
    )

    out = await discovery_jobs.start_job(session, 9)
    assert out.celery_task_id == "retry-task"


@pytest.mark.asyncio
async def test_running_job_cannot_restart():
    job = DiscoveryJob(
        id=10,
        name="Running",
        status=DiscoveryJobStatus.RUNNING.value,
        search_query="x",
        started_at=datetime.now(timezone.utc),
    )
    session = AsyncMock()
    session.get = AsyncMock(return_value=job)

    with pytest.raises(HTTPException) as exc:
        await discovery_jobs.start_job(session, 10)
    assert exc.value.status_code == 400

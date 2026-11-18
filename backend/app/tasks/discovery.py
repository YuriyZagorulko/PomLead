from __future__ import annotations

from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.discovery.pipeline import run_discovery_pipeline


@celery_app.task(name="pomlead.run_discovery_job", bind=True)
def run_discovery_job_task(self, job_id: int) -> dict:
    from app.models import DiscoveryJob

    cancel_flag = {"cancelled": False}
    session = SessionLocal()
    try:
        job = session.get(DiscoveryJob, job_id)
        if not job:
            return {"job_id": job_id, "status": "not_found", "error": "Job row not visible to worker"}
        run_discovery_pipeline(session, job_id, cancel_flag=cancel_flag)
        session.refresh(job)
        return {"job_id": job_id, "status": job.status}
    finally:
        session.close()


@celery_app.task(name="pomlead.cancel_discovery_job")
def cancel_discovery_job_task(job_id: int) -> dict:
    from datetime import datetime, timezone

    from app.core.enums import DiscoveryJobStatus
    from app.models import DiscoveryJob

    session = SessionLocal()
    try:
        job = session.get(DiscoveryJob, job_id)
        if job:
            job.status = DiscoveryJobStatus.CANCELLED.value
            job.finished_at = datetime.now(timezone.utc)
            session.commit()
        return {"job_id": job_id, "cancelled": True}
    finally:
        session.close()

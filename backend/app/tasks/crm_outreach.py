from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.models.crm_outreach import CrmOutreachJob
from app.services.crm_outreach import execute_job, mark_job_dispatch_failure


@celery_app.task(
    name="pomlead.run_outreach_job",
    bind=True,
    max_retries=5,
    default_retry_delay=2,
    acks_late=True,
)
def run_outreach_job(self, job_id: int) -> dict:
    db = SessionLocal()
    try:
        existing = db.get(CrmOutreachJob, job_id)
        if existing is None:
            if self.request.retries < self.max_retries:
                raise self.retry(countdown=min(30, 2 ** self.request.retries))
            return {"job_id": job_id, "status": None}
        job = execute_job(db, job_id)
        if job is None:
            existing = db.get(CrmOutreachJob, job_id)
            if existing is not None and existing.status in {"pending", "queued"} and self.request.retries < self.max_retries:
                raise self.retry(countdown=min(30, 2 ** self.request.retries))
            job = mark_job_dispatch_failure(db, job_id, "Outreach job could not be executed by the worker.")
        if job is not None:
            job.celery_task_id = self.request.id
            db.commit()
        return {"job_id": job_id, "status": None if job is None else job.status}
    finally:
        db.close()
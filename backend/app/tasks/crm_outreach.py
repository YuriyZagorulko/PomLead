from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.services.crm_outreach import execute_job


@celery_app.task(name="pomlead.run_outreach_job", bind=True, max_retries=0, acks_late=True)
def run_outreach_job(self, job_id: int) -> dict:
    db = SessionLocal()
    try:
        job = execute_job(db, job_id)
        if job is not None:
            job.celery_task_id = self.request.id
            db.commit()
        return {"job_id": job_id, "status": None if job is None else job.status}
    finally:
        db.close()

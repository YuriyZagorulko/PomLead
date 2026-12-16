from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.services.partner_generation import execute_job


@celery_app.task(name="pomlead.run_partner_generation_job", bind=True)
def run_partner_generation_job(self, job_id: int) -> dict:
    job = execute_job(job_id, SessionLocal)
    return {"job_id": job_id, "status": None if job is None else job.status}

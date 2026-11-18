from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.email_enrichment.pipeline import run_contact_discovery_job


@celery_app.task(name="pomlead.run_contact_discovery_job", bind=True)
def run_contact_discovery_job_task(self, job_id: int) -> dict:
    session = SessionLocal()
    try:
        run_contact_discovery_job(session, job_id)
        return {"job_id": job_id}
    finally:
        session.close()

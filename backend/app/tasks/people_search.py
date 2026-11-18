from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.people_search.runner import run_people_search_job


@celery_app.task(name="pomlead.run_people_search_job", bind=True, max_retries=3)
def run_people_search_job_task(self, job_id: int) -> dict:
    session = SessionLocal()
    try:
        from app.models.people_search import PeopleSearchJob

        job = session.get(PeopleSearchJob, job_id)
        if not job:
            if self.request.retries < self.max_retries:
                raise self.retry(countdown=2, exc=RuntimeError(f"Job {job_id} not visible yet"))
            return {"job_id": job_id, "status": "not_found", "error": "Job row not visible to worker"}
        run_people_search_job(session, job_id)
        session.refresh(job)
        return {"job_id": job_id, "status": job.status}
    finally:
        session.close()

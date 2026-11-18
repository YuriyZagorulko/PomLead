from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.company_research.runner import run_company_research_job


@celery_app.task(name="pomlead.run_company_research_job", bind=True, max_retries=3)
def run_company_research_job_task(self, research_job_id: int) -> dict:
    session = SessionLocal()
    try:
        from app.models.company_research import PeopleSearchCompanyResearchJob

        job = session.get(PeopleSearchCompanyResearchJob, research_job_id)
        if not job:
            if self.request.retries < self.max_retries:
                raise self.retry(countdown=2, exc=RuntimeError(f"Research job {research_job_id} not visible yet"))
            return {"research_job_id": research_job_id, "status": "not_found"}
        run_company_research_job(session, research_job_id)
        session.refresh(job)
        return {"research_job_id": research_job_id, "status": job.status}
    finally:
        session.close()

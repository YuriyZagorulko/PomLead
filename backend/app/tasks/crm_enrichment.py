from app.celery_app import celery_app
from app.database_sync import SessionLocal
from app.services.crm_enrichment import execute_run


@celery_app.task(
    name="pomlead.run_crm_enrichment_run",
    bind=True,
    max_retries=3,
    acks_late=True,
    reject_on_worker_lost=True,
)
def run_crm_enrichment_task(self, run_id: int) -> dict:
    session = SessionLocal()
    try:
        run = execute_run(session, run_id, claim_token=self.request.id)
        return {"run_id": run_id, "status": run.status if run else "missing"}
    except Exception as exc:
        session.rollback()
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=5) from exc
        return {"run_id": run_id, "status": "failed", "error": str(exc)[:500]}
    finally:
        session.close()

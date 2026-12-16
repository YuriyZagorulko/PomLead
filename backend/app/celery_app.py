from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "pomlead",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    imports=(
        "app.tasks.discovery",
        "app.tasks.contact_discovery",
        "app.tasks.people_search",
        "app.tasks.company_research",
        "app.tasks.crm_enrichment",
        "app.tasks.crm_outreach",
        "app.tasks.partner_agencies",
    ),
)


@celery_app.task(name="pomlead.health_check")
def health_check_task() -> str:
    return "ok"

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.crm_enrichment import CrmEmailCheck, CrmEmailObservation, CrmEnrichmentFact, CrmEnrichmentRun
from app.schemas.crm_enrichment import CoverageOut, FactCreate, FactOut, FactReject, ObservationOut, RunCreate, RunOut
from app.services import crm_enrichment as enrichment
from app.services.crm_enrichment_safety import PUBLIC_COMPANY_FIELDS, PUBLIC_PERSON_FIELDS, current_field_value

router = APIRouter(prefix="/crm/enrichment", tags=["crm-enrichment"])


def _fact_out(sync, fact: CrmEnrichmentFact) -> FactOut:
    record = enrichment._entity(sync, fact.entity_kind, fact.entity_id)
    return FactOut(
        id=fact.id,
        entity_kind=fact.entity_kind,
        entity_id=fact.entity_id,
        field_name=fact.field_name,
        value_text=fact.value_text,
        current_value=current_field_value(record, fact.field_name),
        source=fact.source,
        source_url=fact.source_url,
        retrieved_at=fact.retrieved_at,
        confidence=fact.confidence,
        review_status=fact.review_status,
        tool_name=fact.tool_name,
        evidence_json=fact.evidence_json,
        review_note=fact.review_note,
        reviewed_at=fact.reviewed_at,
    )


def _run_out(sync, run: CrmEnrichmentRun) -> RunOut:
    sync.flush()
    sync.refresh(run)
    return RunOut(
        id=run.id,
        name=run.name,
        status=run.status,
        target_kind=run.target_kind,
        progress_percent=run.progress_percent,
        progress_message=run.progress_message,
        error_message=run.error_message,
        entities_total=run.entities_total,
        entities_done=run.entities_done,
        entities_failed=run.entities_failed,
        entities_skipped=run.entities_skipped,
        credits_used=run.credits_used,
        credit_budget=run.credit_budget,
        estimate=enrichment.estimate_run(run),
        created_at=run.created_at,
    )


def _options(body: RunCreate) -> dict:
    return {
        "tools": body.tools,
        "allow_paid": body.allow_paid,
        "confirm_paid": body.confirm_paid,
        "domain_search": body.domain_search,
        "verify_provider": body.verify_provider,
        "people_providers": body.people_providers,
        "providers": body.providers,
        "credit_budget": str(body.credit_budget),
    }


@router.post("/runs", response_model=RunOut, status_code=201)
async def create_run(body: RunCreate, session: AsyncSession = Depends(get_db)) -> RunOut:
    def work(sync):
        run = enrichment.create_run(
            sync,
            name=body.name,
            companies=body.company_ids,
            people=body.person_ids,
            options=_options(body),
        )
        return _run_out(sync, run)

    return await session.run_sync(work)


@router.get("/runs", response_model=list[RunOut])
async def list_runs(session: AsyncSession = Depends(get_db)) -> list[RunOut]:
    def work(sync):
        runs = sync.scalars(select(CrmEnrichmentRun).order_by(CrmEnrichmentRun.id.desc())).all()
        return [_run_out(sync, run) for run in runs]

    return await session.run_sync(work)


@router.get("/runs/{run_id}", response_model=RunOut)
async def get_run(run_id: int, session: AsyncSession = Depends(get_db)) -> RunOut:
    def work(sync):
        return _run_out(sync, enrichment._run(sync, run_id))

    return await session.run_sync(work)


@router.post("/runs/{run_id}/start", response_model=RunOut)
async def start_run(run_id: int, body: RunCreate | None = None, session: AsyncSession = Depends(get_db)) -> RunOut:
    inline = bool(body and body.inline)

    def work(sync):
        run = enrichment._run(sync, run_id)
        if run.status == "paused":
            raise HTTPException(status_code=409, detail="Run is paused")
        if run.status != "pending":
            raise HTTPException(status_code=409, detail="Run cannot be started")
        if inline:
            return _run_out(sync, enrichment.execute_run(sync, run.id))
        from app.tasks.crm_enrichment import run_crm_enrichment_task

        try:
            queued = run_crm_enrichment_task.delay(run.id)
            run.celery_task_id = queued.id
            run.status = "queued"
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Enrichment queue is unavailable") from exc
        return _run_out(sync, run)

    return await session.run_sync(work)


@router.post("/runs/{run_id}/pause", response_model=RunOut)
async def pause_run(run_id: int, session: AsyncSession = Depends(get_db)) -> RunOut:
    def work(sync):
        return _run_out(sync, enrichment.pause_run(sync, run_id))

    return await session.run_sync(work)


@router.post("/runs/{run_id}/resume", response_model=RunOut)
async def resume_run(run_id: int, session: AsyncSession = Depends(get_db)) -> RunOut:
    def work(sync):
        run = enrichment.resume_run(sync, run_id)
        from app.tasks.crm_enrichment import run_crm_enrichment_task

        try:
            queued = run_crm_enrichment_task.delay(run.id)
            run.celery_task_id = queued.id
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Enrichment queue is unavailable") from exc
        return _run_out(sync, run)

    return await session.run_sync(work)


@router.post("/runs/{run_id}/cancel", response_model=RunOut)
async def cancel_run(run_id: int, session: AsyncSession = Depends(get_db)) -> RunOut:
    def work(sync):
        return _run_out(sync, enrichment.cancel_run(sync, run_id))

    return await session.run_sync(work)


@router.post("/runs/{run_id}/retry", response_model=RunOut)
async def retry_run(run_id: int, session: AsyncSession = Depends(get_db)) -> RunOut:
    def work(sync):
        run = enrichment.retry_failed(sync, run_id)
        from app.tasks.crm_enrichment import run_crm_enrichment_task

        try:
            queued = run_crm_enrichment_task.delay(run.id)
            run.celery_task_id = queued.id
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Enrichment queue is unavailable") from exc
        return _run_out(sync, run)

    return await session.run_sync(work)


@router.post("/facts", response_model=FactOut, status_code=201)
async def create_fact(body: FactCreate, session: AsyncSession = Depends(get_db)) -> FactOut:
    def work(sync):
        fact = enrichment.create_manual_fact(sync, **body.model_dump())
        return _fact_out(sync, fact)

    return await session.run_sync(work)


@router.get("/facts", response_model=list[FactOut])
async def list_facts(
    review_status: str | None = None,
    session: AsyncSession = Depends(get_db),
) -> list[FactOut]:
    def work(sync):
        query = select(CrmEnrichmentFact).order_by(CrmEnrichmentFact.id.desc())
        if review_status:
            query = query.where(CrmEnrichmentFact.review_status == review_status)
        return [_fact_out(sync, fact) for fact in sync.scalars(query.limit(200)).all()]

    return await session.run_sync(work)


@router.post("/facts/{fact_id}/accept", response_model=FactOut)
async def accept_fact(fact_id: int, session: AsyncSession = Depends(get_db)) -> FactOut:
    def work(sync):
        return _fact_out(sync, enrichment.accept_fact(sync, fact_id))

    return await session.run_sync(work)


@router.post("/facts/{fact_id}/reject", response_model=FactOut)
async def reject_fact(fact_id: int, body: FactReject, session: AsyncSession = Depends(get_db)) -> FactOut:
    def work(sync):
        return _fact_out(sync, enrichment.reject_fact(sync, fact_id, body.note))

    return await session.run_sync(work)


def _coverage(sync, kind: str, entity_id: int) -> CoverageOut:
    record = enrichment._entity(sync, kind, entity_id)
    fields = PUBLIC_COMPANY_FIELDS if kind == "company" else PUBLIC_PERSON_FIELDS
    missing = [name for name in fields if name not in {"proposed_person", "company_person_job_title", "company_person_is_current"} and current_field_value(record, name) is None]
    facts = sync.scalars(
        select(CrmEnrichmentFact).where(CrmEnrichmentFact.entity_kind == kind, CrmEnrichmentFact.entity_id == entity_id)
    ).all()
    observations = sync.scalars(
        select(CrmEmailObservation).where(CrmEmailObservation.owner_kind == kind, CrmEmailObservation.owner_id == entity_id)
    ).all()
    emails = []
    for observation in observations:
        checks = sync.scalars(select(CrmEmailCheck).where(CrmEmailCheck.observation_id == observation.id)).all()
        emails.append(
            ObservationOut(
                id=observation.id,
                email=observation.email,
                discovery_source=observation.discovery_source,
                source_url=observation.source_url,
                retrieved_at=observation.retrieved_at,
                observation_status=observation.observation_status,
                checks=[
                    {
                        "id": item.id,
                        "method": item.method,
                        "provider": item.provider,
                        "result": item.result,
                        "checked_at": item.checked_at,
                        "credit_cost": item.credit_cost,
                    }
                    for item in checks
                ],
            )
        )
    return CoverageOut(missing_fields=missing, facts=[_fact_out(sync, fact) for fact in facts], emails=emails)


@router.get("/companies/{company_id}/facts", response_model=CoverageOut)
async def company_facts(company_id: int, session: AsyncSession = Depends(get_db)) -> CoverageOut:
    return await session.run_sync(lambda sync: _coverage(sync, "company", company_id))


@router.get("/people/{person_id}/facts", response_model=CoverageOut)
async def person_facts(person_id: int, session: AsyncSession = Depends(get_db)) -> CoverageOut:
    return await session.run_sync(lambda sync: _coverage(sync, "person", person_id))


@router.post("/companies/{company_id}/enrich", response_model=RunOut, status_code=201)
async def enrich_company(company_id: int, body: RunCreate, session: AsyncSession = Depends(get_db)) -> RunOut:
    body.company_ids = [company_id]
    body.person_ids = []
    return await create_run(body, session)


@router.post("/people/{person_id}/enrich", response_model=RunOut, status_code=201)
async def enrich_person(person_id: int, body: RunCreate, session: AsyncSession = Depends(get_db)) -> RunOut:
    body.person_ids = [person_id]
    body.company_ids = []
    return await create_run(body, session)

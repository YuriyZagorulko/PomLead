from fastapi import APIRouter, Depends, Query, UploadFile, File
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import IntegrationKind, LeadStatus
from app.database import get_db
from app.models.lead_search import LeadSearchProfile
from app.schemas.crm import (
    CompanyCreate,
    CompanyOut,
    CompanyUpdate,
    ContactCreate,
    ContactOut,
    ContactUpdate,
    DashboardStats,
    PaginatedCompanies,
    PaginatedContacts,
)
from app.schemas.discovery import (
    DiscoveryImportRequest,
    DiscoveryImportResponse,
    DiscoveryJobCreate,
    DiscoveryJobOut,
    PaginatedDiscoveryJobs,
    PaginatedDiscoveryResults,
)
from app.schemas.lead_search import (
    CountryOptionOut,
    LeadSearchProfileCreate,
    LeadSearchProfileOut,
    LeadSearchProfileUpdate,
    LeadSearchRunRequest,
    PlanQueriesRequest,
    QueryPlanOut,
)
from app.schemas.enrichment import (
    ContactDiscoveryImportRequest,
    ContactDiscoveryJobCreate,
    ContactDiscoveryJobOut,
    ContactDiscoveryResultOut,
    PaginatedContactDiscoveryJobs,
    PaginatedContactDiscoveryResults,
)
from app.schemas.ai_configurations import (
    AIActiveConfigurationResponse,
    AIConfigurationCreate,
    AIConfigurationPublic,
    AIConfigurationTestResult,
    AIConfigurationUpdate,
    AIModelListResponse,
    ProviderCatalogItem,
)
from app.schemas.settings import IntegrationConfigUpdate, IntegrationPublic, IntegrationTestResult
from app.services import (
    ai_configurations,
    company_crud,
    contact_crud,
    contact_discovery,
    dashboard_settings,
    discovery_jobs,
    lead_enrichment,
    lead_searches,
    people_search as people_search_service,
    people_search_profiles,
    company_research as company_research_service,
)
from app.schemas.lead_enrichment import CompanyEnrichmentOut, EnrichmentBatchRequest
from app.schemas.company_research import (
    CompanyResearchAnalyzeRequest,
    CompanyResearchCompanyOut,
    CompanyResearchJobOut,
    PaginatedCompanyResearchCompanies,
)
from app.schemas.people_search import (
    PaginatedPeopleSearchJobs,
    PaginatedPeopleSearchResults,
    PeopleSearchEnrichmentEstimate,
    PeopleSearchEnrichmentEstimateOut,
    PeopleSearchEnrichmentRequest,
    PeopleSearchEnrichmentResponse,
    PeopleSearchImportRequest,
    PeopleSearchJobCreate,
    PeopleSearchJobOut,
    PeopleSearchProfileCreate,
    PeopleSearchProfileOut,
    PeopleSearchProfileUpdate,
    PeopleSearchRunRequest,
    ProviderStatusOut,
)

router = APIRouter()


@router.get("/dashboard/stats", response_model=DashboardStats)
async def dashboard_stats(session: AsyncSession = Depends(get_db)) -> DashboardStats:
    return await dashboard_settings.get_dashboard_stats(session)


@router.get("/companies", response_model=PaginatedCompanies)
async def list_companies(
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = None,
    country: str | None = None,
    industry: str | None = None,
    lead_status: LeadStatus | None = None,
    enrichment_status: str | None = None,
    has_decision_maker: bool | None = None,
    has_verified_email: bool | None = None,
    has_linkedin: bool | None = None,
    has_phone: bool | None = None,
) -> PaginatedCompanies:
    return await company_crud.list_companies(
        session,
        page=page,
        page_size=page_size,
        search=search,
        country=country,
        industry=industry,
        lead_status=lead_status.value if lead_status else None,
        enrichment_status=enrichment_status,
        has_decision_maker=has_decision_maker,
        has_verified_email=has_verified_email,
        has_linkedin=has_linkedin,
        has_phone=has_phone,
    )


@router.post("/companies", response_model=CompanyOut, status_code=201)
async def create_company(data: CompanyCreate, session: AsyncSession = Depends(get_db)) -> CompanyOut:
    return await company_crud.create_company(session, data)


@router.get("/companies/{company_id}", response_model=CompanyOut)
async def get_company(company_id: int, session: AsyncSession = Depends(get_db)) -> CompanyOut:
    from app.services.companies import load_company

    company = await load_company(session, company_id)
    if not company:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Company not found")
    return company_crud.company_to_out(company)


@router.patch("/companies/{company_id}", response_model=CompanyOut)
async def update_company(
    company_id: int, data: CompanyUpdate, session: AsyncSession = Depends(get_db)
) -> CompanyOut:
    return await company_crud.update_company(session, company_id, data)


@router.delete("/companies/{company_id}", status_code=204)
async def delete_company(company_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await company_crud.delete_company(session, company_id)


@router.post("/companies/{company_id}/enrich", response_model=CompanyEnrichmentOut)
async def enrich_one_company(
    company_id: int,
    force_refresh: bool = Query(False),
    session: AsyncSession = Depends(get_db),
) -> CompanyEnrichmentOut:
    return await lead_enrichment.enrich_company(session, company_id, force_refresh=force_refresh)


@router.post("/companies/enrich-batch", response_model=list[CompanyEnrichmentOut])
async def enrich_companies_batch(
    data: EnrichmentBatchRequest,
    session: AsyncSession = Depends(get_db),
) -> list[CompanyEnrichmentOut]:
    return await lead_enrichment.enrich_companies(session, data)


@router.get("/companies/export/csv")
async def export_companies(session: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    csv_data = await company_crud.export_companies_csv(session)
    return PlainTextResponse(csv_data, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=companies.csv"})


@router.post("/companies/import/csv")
async def import_companies(
    file: UploadFile = File(...), session: AsyncSession = Depends(get_db)
) -> dict[str, int]:
    content = (await file.read()).decode("utf-8-sig")
    return await company_crud.import_companies_csv(session, content)


@router.get("/contacts", response_model=PaginatedContacts)
async def list_contacts(
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: str | None = None,
    email_status: str | None = None,
    company_id: int | None = None,
) -> PaginatedContacts:
    return await contact_crud.list_contacts(
        session, page=page, page_size=page_size, search=search, email_status=email_status, company_id=company_id
    )


@router.post("/contacts", response_model=ContactOut, status_code=201)
async def create_contact(data: ContactCreate, session: AsyncSession = Depends(get_db)) -> ContactOut:
    return await contact_crud.create_contact(session, data)


@router.get("/contacts/{contact_id}", response_model=ContactOut)
async def get_contact(contact_id: int, session: AsyncSession = Depends(get_db)) -> ContactOut:
    return await contact_crud.get_contact(session, contact_id)


@router.patch("/contacts/{contact_id}", response_model=ContactOut)
async def update_contact(
    contact_id: int, data: ContactUpdate, session: AsyncSession = Depends(get_db)
) -> ContactOut:
    return await contact_crud.update_contact(session, contact_id, data)


@router.delete("/contacts/{contact_id}", status_code=204)
async def delete_contact(contact_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await contact_crud.delete_contact(session, contact_id)


@router.get("/contacts/export/csv")
async def export_contacts(session: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    csv_data = await contact_crud.export_contacts_csv(session)
    return PlainTextResponse(csv_data, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=contacts.csv"})


@router.post("/contacts/import/csv")
async def import_contacts(file: UploadFile = File(...), session: AsyncSession = Depends(get_db)) -> dict[str, int]:
    content = (await file.read()).decode("utf-8-sig")
    return await contact_crud.import_contacts_csv(session, content)


@router.get("/settings/integrations", response_model=list[IntegrationPublic])
async def list_integrations(session: AsyncSession = Depends(get_db)) -> list[IntegrationPublic]:
    return await dashboard_settings.list_integrations(session)


@router.patch("/settings/integrations/{kind}", response_model=IntegrationPublic)
async def update_integration(
    kind: IntegrationKind, data: IntegrationConfigUpdate, session: AsyncSession = Depends(get_db)
) -> IntegrationPublic:
    return await dashboard_settings.update_integration(session, kind, data)


@router.post("/settings/integrations/{kind}/test", response_model=IntegrationTestResult)
async def test_integration(
    kind: IntegrationKind, session: AsyncSession = Depends(get_db)
) -> IntegrationTestResult:
    return await dashboard_settings.test_integration(session, kind)


@router.get("/ai/providers", response_model=list[ProviderCatalogItem])
async def ai_provider_catalog() -> list[ProviderCatalogItem]:
    return await ai_configurations.provider_catalog()


@router.get("/ai/configurations", response_model=list[AIConfigurationPublic])
async def list_ai_configurations(session: AsyncSession = Depends(get_db)) -> list[AIConfigurationPublic]:
    return await ai_configurations.list_configurations(session)


@router.post("/ai/configurations", response_model=AIConfigurationPublic, status_code=201)
async def create_ai_configuration(
    data: AIConfigurationCreate, session: AsyncSession = Depends(get_db)
) -> AIConfigurationPublic:
    return await ai_configurations.create_configuration(session, data)


@router.put("/ai/configurations/{config_id}", response_model=AIConfigurationPublic)
async def update_ai_configuration(
    config_id: int, data: AIConfigurationUpdate, session: AsyncSession = Depends(get_db)
) -> AIConfigurationPublic:
    return await ai_configurations.update_configuration(session, config_id, data)


@router.delete("/ai/configurations/{config_id}", status_code=204)
async def delete_ai_configuration(config_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await ai_configurations.delete_configuration(session, config_id)


@router.post("/ai/configurations/{config_id}/test", response_model=AIConfigurationTestResult)
async def test_ai_configuration(
    config_id: int, session: AsyncSession = Depends(get_db)
) -> AIConfigurationTestResult:
    return await ai_configurations.test_configuration(session, config_id)


@router.get("/ai/configurations/{config_id}/models", response_model=AIModelListResponse)
async def list_ai_configuration_models(
    config_id: int, session: AsyncSession = Depends(get_db)
) -> AIModelListResponse:
    return await ai_configurations.list_configuration_models(session, config_id)


@router.put("/ai/configurations/{config_id}/active", response_model=AIConfigurationPublic)
async def set_active_ai_configuration(
    config_id: int, session: AsyncSession = Depends(get_db)
) -> AIConfigurationPublic:
    return await ai_configurations.set_active_configuration(session, config_id)


@router.get("/ai/active", response_model=AIActiveConfigurationResponse)
async def get_active_ai_configuration(
    session: AsyncSession = Depends(get_db),
) -> AIActiveConfigurationResponse:
    return await ai_configurations.get_active(session)


@router.get("/discovery/search-api/status")
async def discovery_search_api_status() -> dict:
    from app.database_sync import SessionLocal
    from app.discovery.search.factory import get_search_api_status

    sync = SessionLocal()
    try:
        return get_search_api_status(sync)
    finally:
        sync.close()


@router.get("/discovery/sources")
async def discovery_sources() -> list[dict[str, str]]:
    return await discovery_jobs.list_sources()


@router.get("/lead-searches/countries", response_model=list[CountryOptionOut])
async def lead_search_countries() -> list[CountryOptionOut]:
    from app.core.search_countries import SEARCH_COUNTRY_OPTIONS

    return [
        CountryOptionOut(id=c.id, label=c.label, brave_country_code=c.brave_country_code)
        for c in SEARCH_COUNTRY_OPTIONS
    ]


@router.get("/lead-searches", response_model=list[LeadSearchProfileOut])
async def list_lead_searches(session: AsyncSession = Depends(get_db)) -> list[LeadSearchProfileOut]:
    return await lead_searches.list_profiles(session)


@router.post("/lead-searches", response_model=LeadSearchProfileOut, status_code=201)
async def create_lead_search(
    data: LeadSearchProfileCreate, session: AsyncSession = Depends(get_db)
) -> LeadSearchProfileOut:
    return await lead_searches.create_profile(session, data)


@router.get("/lead-searches/{profile_id}", response_model=LeadSearchProfileOut)
async def get_lead_search(profile_id: int, session: AsyncSession = Depends(get_db)) -> LeadSearchProfileOut:
    return await lead_searches.get_profile(session, profile_id)


@router.put("/lead-searches/{profile_id}", response_model=LeadSearchProfileOut)
async def update_lead_search(
    profile_id: int, data: LeadSearchProfileUpdate, session: AsyncSession = Depends(get_db)
) -> LeadSearchProfileOut:
    return await lead_searches.update_profile(session, profile_id, data)


@router.delete("/lead-searches/{profile_id}", status_code=204)
async def delete_lead_search(profile_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await lead_searches.delete_profile(session, profile_id)


@router.post("/lead-searches/{profile_id}/duplicate", response_model=LeadSearchProfileOut, status_code=201)
async def duplicate_lead_search(
    profile_id: int, session: AsyncSession = Depends(get_db)
) -> LeadSearchProfileOut:
    return await lead_searches.duplicate_profile(session, profile_id)


@router.post("/lead-searches/plan-queries", response_model=QueryPlanOut)
async def plan_lead_search_queries(data: PlanQueriesRequest) -> QueryPlanOut:
    return lead_searches.plan_queries_preview(data)


@router.post("/lead-searches/{profile_id}/plan-queries", response_model=QueryPlanOut)
async def plan_lead_search_queries_for_profile(
    profile_id: int, session: AsyncSession = Depends(get_db)
) -> QueryPlanOut:
    row = await session.get(LeadSearchProfile, profile_id)
    if not row:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Search profile not found")
    return lead_searches.plan_queries_for_profile(row)


@router.post("/lead-searches/{profile_id}/run", response_model=DiscoveryJobOut)
async def run_lead_search(
    profile_id: int,
    body: LeadSearchRunRequest | None = None,
    session: AsyncSession = Depends(get_db),
) -> DiscoveryJobOut:
    auto = body.auto_start if body else True
    return await lead_searches.run_profile(session, profile_id, auto_start=auto)


@router.get("/lead-searches/{profile_id}/jobs", response_model=PaginatedDiscoveryJobs)
async def lead_search_jobs(profile_id: int, session: AsyncSession = Depends(get_db)) -> PaginatedDiscoveryJobs:
    return await lead_searches.list_profile_jobs(session, profile_id)


@router.get("/discovery/jobs", response_model=PaginatedDiscoveryJobs)
async def list_discovery_jobs(
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    lead_search_profile_id: int | None = None,
) -> PaginatedDiscoveryJobs:
    return await discovery_jobs.list_jobs(
        session, page=page, page_size=page_size, lead_search_profile_id=lead_search_profile_id
    )


@router.post("/discovery/jobs", response_model=DiscoveryJobOut, status_code=201)
async def create_discovery_job(
    data: DiscoveryJobCreate, session: AsyncSession = Depends(get_db)
) -> DiscoveryJobOut:
    job = await discovery_jobs.create_job(session, data)
    if data.auto_start:
        return await discovery_jobs.start_job(session, job.id)
    return job


@router.get("/discovery/jobs/{job_id}", response_model=DiscoveryJobOut)
async def get_discovery_job(job_id: int, session: AsyncSession = Depends(get_db)) -> DiscoveryJobOut:
    return await discovery_jobs.get_job(session, job_id)


@router.post("/discovery/jobs/{job_id}/start", response_model=DiscoveryJobOut)
async def start_discovery_job(job_id: int, session: AsyncSession = Depends(get_db)) -> DiscoveryJobOut:
    return await discovery_jobs.start_job(session, job_id)


@router.post("/discovery/jobs/{job_id}/cancel", response_model=DiscoveryJobOut)
async def cancel_discovery_job(job_id: int, session: AsyncSession = Depends(get_db)) -> DiscoveryJobOut:
    return await discovery_jobs.cancel_job(session, job_id)


@router.get("/discovery/jobs/{job_id}/results", response_model=PaginatedDiscoveryResults)
async def discovery_job_results(
    job_id: int,
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> PaginatedDiscoveryResults:
    return await discovery_jobs.list_job_results(session, job_id, page=page, page_size=page_size)


@router.post("/discovery/results/import", response_model=DiscoveryImportResponse)
async def import_discovery_results(
    data: DiscoveryImportRequest, session: AsyncSession = Depends(get_db)
) -> DiscoveryImportResponse:
    payload = await discovery_jobs.import_results(session, data)
    return DiscoveryImportResponse(**payload)


@router.get("/contact-discovery/roles")
async def contact_discovery_roles() -> list[dict[str, str]]:
    return await contact_discovery.list_target_roles()


@router.get("/contact-discovery/hunter/capabilities")
async def hunter_capabilities(session: AsyncSession = Depends(get_db)) -> dict:
    return await contact_discovery.hunter_capabilities(session)


@router.get("/contact-discovery/jobs", response_model=PaginatedContactDiscoveryJobs)
async def list_contact_discovery_jobs(
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> PaginatedContactDiscoveryJobs:
    return await contact_discovery.list_jobs(session, page=page, page_size=page_size)


@router.post("/contact-discovery/jobs", response_model=ContactDiscoveryJobOut, status_code=201)
async def create_contact_discovery_job(
    data: ContactDiscoveryJobCreate, session: AsyncSession = Depends(get_db)
) -> ContactDiscoveryJobOut:
    return await contact_discovery.create_job(session, data)


@router.get("/contact-discovery/jobs/{job_id}", response_model=ContactDiscoveryJobOut)
async def get_contact_discovery_job(job_id: int, session: AsyncSession = Depends(get_db)) -> ContactDiscoveryJobOut:
    return await contact_discovery.get_job(session, job_id)


@router.post("/contact-discovery/jobs/{job_id}/start", response_model=ContactDiscoveryJobOut)
async def start_contact_discovery_job(
    job_id: int, session: AsyncSession = Depends(get_db)
) -> ContactDiscoveryJobOut:
    return await contact_discovery.start_job(session, job_id)


@router.get("/contact-discovery/jobs/{job_id}/results", response_model=PaginatedContactDiscoveryResults)
async def contact_discovery_results(
    job_id: int,
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    company_id: int | None = None,
    role: str | None = None,
    provider: str | None = None,
    email_status: str | None = None,
    verification_status: str | None = None,
) -> PaginatedContactDiscoveryResults:
    return await contact_discovery.list_results(
        session,
        job_id,
        page=page,
        page_size=page_size,
        company_id=company_id,
        role=role,
        provider=provider,
        email_status=email_status,
        verification_status=verification_status,
    )


@router.post("/contact-discovery/results/import")
async def import_contact_discovery_results(
    data: ContactDiscoveryImportRequest, session: AsyncSession = Depends(get_db)
) -> dict[str, int]:
    return await contact_discovery.import_results(session, data)


@router.get("/contact-discovery/jobs/{job_id}/export/csv")
async def export_contact_discovery_csv(job_id: int, session: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    csv_data = await contact_discovery.export_results_csv(session, job_id)
    return PlainTextResponse(csv_data, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=contact-discovery.csv"})


@router.post("/contact-discovery/results/{result_id}/re-enrich", response_model=ContactDiscoveryResultOut)
async def re_enrich_contact_result(
    result_id: int,
    force_refresh: bool = True,
    session: AsyncSession = Depends(get_db),
) -> ContactDiscoveryResultOut:
    return await contact_discovery.re_enrich_result(session, result_id, force_refresh=force_refresh)


@router.post("/contact-discovery/results/{result_id}/preferred", response_model=ContactDiscoveryResultOut)
async def set_preferred_contact_email(result_id: int, session: AsyncSession = Depends(get_db)) -> ContactDiscoveryResultOut:
    return await contact_discovery.mark_preferred_email(session, result_id)


@router.get("/people-search/providers", response_model=list[ProviderStatusOut])
async def people_search_providers(session: AsyncSession = Depends(get_db)) -> list[ProviderStatusOut]:
    return await people_search_service.list_provider_status(session)


@router.get("/people-search/saved-searches", response_model=list[PeopleSearchProfileOut])
async def list_people_search_saved_searches(session: AsyncSession = Depends(get_db)) -> list[PeopleSearchProfileOut]:
    return await people_search_profiles.list_profiles(session)


@router.post("/people-search/saved-searches", response_model=PeopleSearchProfileOut, status_code=201)
async def create_people_search_saved_search(
    data: PeopleSearchProfileCreate, session: AsyncSession = Depends(get_db)
) -> PeopleSearchProfileOut:
    return await people_search_profiles.create_profile(session, data)


@router.get("/people-search/saved-searches/{profile_id}", response_model=PeopleSearchProfileOut)
async def get_people_search_saved_search(
    profile_id: int, session: AsyncSession = Depends(get_db)
) -> PeopleSearchProfileOut:
    return await people_search_profiles.get_profile(session, profile_id)


@router.put("/people-search/saved-searches/{profile_id}", response_model=PeopleSearchProfileOut)
async def update_people_search_saved_search(
    profile_id: int, data: PeopleSearchProfileUpdate, session: AsyncSession = Depends(get_db)
) -> PeopleSearchProfileOut:
    return await people_search_profiles.update_profile(session, profile_id, data)


@router.delete("/people-search/saved-searches/{profile_id}", status_code=204)
async def delete_people_search_saved_search(profile_id: int, session: AsyncSession = Depends(get_db)) -> None:
    await people_search_profiles.delete_profile(session, profile_id)


@router.post("/people-search/saved-searches/{profile_id}/duplicate", response_model=PeopleSearchProfileOut, status_code=201)
async def duplicate_people_search_saved_search(
    profile_id: int, session: AsyncSession = Depends(get_db)
) -> PeopleSearchProfileOut:
    return await people_search_profiles.duplicate_profile(session, profile_id)


@router.post("/people-search/saved-searches/{profile_id}/run", response_model=PeopleSearchJobOut)
async def run_people_search_saved_search(
    profile_id: int, data: PeopleSearchRunRequest, session: AsyncSession = Depends(get_db)
) -> PeopleSearchJobOut:
    return await people_search_profiles.run_profile(session, profile_id, data)


@router.get("/people-search/saved-searches/{profile_id}/jobs", response_model=PaginatedPeopleSearchJobs)
async def list_people_search_saved_search_jobs(
    profile_id: int, session: AsyncSession = Depends(get_db)
) -> PaginatedPeopleSearchJobs:
    return await people_search_profiles.list_profile_jobs(session, profile_id)


@router.get("/people-search/jobs", response_model=PaginatedPeopleSearchJobs)
async def list_people_search_jobs(
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> PaginatedPeopleSearchJobs:
    return await people_search_service.list_jobs(session, page=page, page_size=page_size)


@router.post("/people-search/jobs", response_model=PeopleSearchJobOut, status_code=201)
async def create_people_search_job(
    data: PeopleSearchJobCreate, session: AsyncSession = Depends(get_db)
) -> PeopleSearchJobOut:
    return await people_search_service.create_job(session, data)


@router.get("/people-search/jobs/{job_id}", response_model=PeopleSearchJobOut)
async def get_people_search_job(job_id: int, session: AsyncSession = Depends(get_db)) -> PeopleSearchJobOut:
    return await people_search_service.get_job(session, job_id)


@router.post("/people-search/jobs/{job_id}/start", response_model=PeopleSearchJobOut)
async def start_people_search_job(job_id: int, session: AsyncSession = Depends(get_db)) -> PeopleSearchJobOut:
    return await people_search_service.start_job(session, job_id)


@router.get("/people-search/jobs/{job_id}/results", response_model=PaginatedPeopleSearchResults)
async def people_search_results(
    job_id: int,
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    provider: str | None = None,
    min_score: int | None = None,
    company_qualification: str | None = None,
) -> PaginatedPeopleSearchResults:
    return await people_search_service.list_results(
        session,
        job_id,
        page=page,
        page_size=page_size,
        provider=provider,
        min_score=min_score,
        company_qualification=company_qualification,
    )


@router.get("/people-search/jobs/{job_id}/company-research", response_model=CompanyResearchJobOut | None)
async def get_people_search_company_research(
    job_id: int, session: AsyncSession = Depends(get_db)
) -> CompanyResearchJobOut | None:
    return await company_research_service.get_latest_research_job(session, job_id)


@router.post("/people-search/jobs/{job_id}/company-research/analyze", response_model=CompanyResearchJobOut)
async def analyze_people_search_companies(
    job_id: int,
    data: CompanyResearchAnalyzeRequest,
    session: AsyncSession = Depends(get_db),
) -> CompanyResearchJobOut:
    return await company_research_service.analyze_companies(session, job_id, data)


@router.get(
    "/people-search/jobs/{job_id}/company-research/companies",
    response_model=PaginatedCompanyResearchCompanies,
)
async def list_people_search_company_research(
    job_id: int,
    session: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    qualification: str | None = None,
    research_status: str | None = None,
    sort: str = Query("company_fit_score"),
) -> PaginatedCompanyResearchCompanies:
    return await company_research_service.list_companies(
        session,
        job_id,
        page=page,
        page_size=page_size,
        qualification=qualification,
        research_status=research_status,
        sort=sort,
    )


@router.get(
    "/people-search/jobs/{job_id}/company-research/companies/{company_result_id}",
    response_model=CompanyResearchCompanyOut,
)
async def get_people_search_company_research_detail(
    job_id: int,
    company_result_id: int,
    session: AsyncSession = Depends(get_db),
) -> CompanyResearchCompanyOut:
    return await company_research_service.get_company(session, job_id, company_result_id)


@router.get("/people-search/jobs/{job_id}/company-research/companies/{company_result_id}/people")
async def list_people_at_researched_company(
    job_id: int,
    company_result_id: int,
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await company_research_service.list_people_for_company(session, job_id, company_result_id)


@router.post("/people-search/jobs/{job_id}/enrichment/estimate", response_model=PeopleSearchEnrichmentEstimateOut)
async def people_search_enrichment_estimate(
    job_id: int, data: PeopleSearchEnrichmentEstimate, session: AsyncSession = Depends(get_db)
) -> PeopleSearchEnrichmentEstimateOut:
    return await people_search_service.estimate_enrichment(session, job_id, data)


@router.post("/people-search/jobs/{job_id}/enrichment", response_model=PeopleSearchEnrichmentResponse)
async def people_search_enrichment(
    job_id: int, data: PeopleSearchEnrichmentRequest, session: AsyncSession = Depends(get_db)
) -> PeopleSearchEnrichmentResponse:
    return await people_search_service.enrich_results(session, job_id, data)


@router.post("/people-search/results/import")
async def import_people_search_results(
    data: PeopleSearchImportRequest, session: AsyncSession = Depends(get_db)
) -> dict[str, int]:
    return await people_search_service.import_results(session, data)


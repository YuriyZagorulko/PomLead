import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.crm_enrichment import router as crm_enrichment_router
from app.api.crm_outreach import router as crm_outreach_router
from app.api.crm_tags import router as crm_tags_router
from app.api.crm_foundation import router as crm_router
from app.api.partner_agencies import router as partner_agencies_router
from app.api.partner_outreach import router as partner_outreach_router
from app.api.routes import router
from app.config import get_settings

settings = get_settings()
logging.basicConfig(level=settings.log_level)

app = FastAPI(title="PomLead API", version="0.1.0", description="AI Lead Generation & Outreach CRM")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")
app.include_router(crm_router, prefix="/api/v1")
app.include_router(crm_enrichment_router, prefix="/api/v1")
app.include_router(crm_tags_router, prefix="/api/v1")
app.include_router(crm_outreach_router, prefix="/api/v1")
app.include_router(partner_outreach_router, prefix="/api/v1")  # before agencies: fixed paths first
app.include_router(partner_agencies_router, prefix="/api/v1")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "pomlead-backend"}

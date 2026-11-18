import pytest
from httpx import AsyncClient

from app.models import Contact
from app.services.contact_crud import contact_eligible_for_sending
from app.core.enums import EmailStatus
from app.core.domain import normalize_domain


@pytest.mark.asyncio
async def test_health(async_client: AsyncClient):
    r = await async_client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_duplicate_company_by_domain(async_client: AsyncClient):
    payload = {"name": "Acme", "website": "https://www.acme.com/about"}
    r1 = await async_client.post("/api/v1/companies", json=payload)
    assert r1.status_code == 201
    r2 = await async_client.post("/api/v1/companies", json={"name": "Acme Corp", "website": "http://acme.com"})
    assert r2.status_code == 409


@pytest.mark.asyncio
async def test_company_csv_import_skips_duplicate(async_client: AsyncClient):
    await async_client.post("/api/v1/companies", json={"name": "Beta", "website": "beta.io"})
    csv_body = "name,website\nBeta Inc,beta.io\nGamma,gamma.io\n"
    r = await async_client.post(
        "/api/v1/companies/import/csv",
        files={"file": ("companies.csv", csv_body, "text/csv")},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["created"] == 1
    assert data["skipped"] == 1


def test_normalize_domain():
    assert normalize_domain("WWW.Example.COM/path") == "example.com"
    assert normalize_domain(None) is None


def test_inferred_email_not_eligible_for_sending():
    c = Contact(email="a@b.com", email_status=EmailStatus.INFERRED.value, suppressed=False)
    assert contact_eligible_for_sending(c) is False


def test_suppressed_contact_not_eligible():
    c = Contact(email="a@b.com", email_status=EmailStatus.VERIFIED.value, suppressed=True)
    assert contact_eligible_for_sending(c) is False


def test_verified_contact_eligible():
    c = Contact(email="a@b.com", email_status=EmailStatus.VERIFIED.value, suppressed=False)
    assert contact_eligible_for_sending(c) is True


@pytest.mark.asyncio
async def test_integrations_list(async_client: AsyncClient):
    r = await async_client.get("/api/v1/settings/integrations")
    assert r.status_code == 200
    kinds = {item["kind"] for item in r.json()}
    assert "openai" in kinds

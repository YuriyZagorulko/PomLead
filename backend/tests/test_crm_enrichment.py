import json

import pytest
from httpx import AsyncClient

from app.services.crm_enrichment_extract import extract_public_page, keep_cited_model_facts, map_provider_email_result
from app.services.crm_enrichment_safety import assert_public_http_url


def test_public_page_extracts_cited_contacts_without_calling_a_provider():
    html = """
    <a href="mailto:hello@kept.example">Email</a>
    <a href="https://www.linkedin.com/company/kept">LinkedIn</a>
    <p>Ada Lovelace, CEO</p>
    """
    facts = extract_public_page(html, "https://kept.example/about")
    fields = {fact.field_name: fact.value_text for fact in facts}
    assert fields["website"] == "https://kept.example/about"
    assert fields["normalized_domain"] == "kept.example"
    assert fields["general_email"] == "hello@kept.example"
    assert "linkedin.com/company/kept" in fields["linkedin_url"]
    assert "Ada Lovelace" in fields["proposed_person"]
    assert all(fact.source_url == "https://kept.example/about" for fact in facts)


def test_model_facts_without_tool_urls_are_discarded():
    payload = {
        "facts": [
            {"field_name": "city", "value": "Austin", "source_url": "https://kept.example/about", "confidence": "probable"},
            {"field_name": "city", "value": "Dallas", "source_url": "https://invented.example/nope", "confidence": "high"},
        ]
    }
    kept = keep_cited_model_facts(payload, {"https://kept.example/about"})
    assert len(kept) == 1
    assert kept[0].value_text == "Austin"
    assert map_provider_email_result("accept_all") == "catch_all"
    assert map_provider_email_result("valid") == "valid"


def test_private_urls_are_rejected():
    with pytest.raises(Exception):
        assert_public_http_url("http://127.0.0.1/admin")
    with pytest.raises(Exception):
        assert_public_http_url("file:///etc/passwd")


async def test_review_accepts_empty_field_and_blocks_protected_value(async_client: AsyncClient):
    created = await async_client.post(
        "/api/v1/crm/companies",
        json={"name": "Review Co", "country": "USA", "data_status": "unconfirmed", "provenance": {"country": {"source": "research", "confidence": "confirmed"}}},
    )
    assert created.status_code == 201, created.text
    company_id = created.json()["id"]

    city = await async_client.post(
        "/api/v1/crm/enrichment/facts",
        json={
            "entity_kind": "company",
            "entity_id": company_id,
            "field_name": "city",
            "value_text": "Austin",
            "source": "public site",
            "source_url": "https://kept.example/about",
            "confidence": "probable",
            "evidence": "About page",
        },
    )
    assert city.status_code == 201, city.text
    second = await async_client.post(
        "/api/v1/crm/enrichment/facts",
        json={
            "entity_kind": "company",
            "entity_id": company_id,
            "field_name": "city",
            "value_text": "Dallas",
            "source": "second source",
            "source_url": "https://kept.example/contact",
            "confidence": "low",
        },
    )
    assert second.status_code == 201
    accepted = await async_client.post(f"/api/v1/crm/enrichment/facts/{city.json()['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    company = await async_client.get(f"/api/v1/crm/companies/{company_id}")
    assert company.json()["city"] == "Austin"
    assert company.json()["data_status"] == "unconfirmed"
    assert company.json()["country"] == "USA"
    again = await async_client.post(f"/api/v1/crm/enrichment/facts/{city.json()['id']}/accept")
    assert again.status_code == 409

    conflict = await async_client.post(
        "/api/v1/crm/enrichment/facts",
        json={
            "entity_kind": "company",
            "entity_id": company_id,
            "field_name": "country",
            "value_text": "Canada",
            "source": "guess",
            "source_url": "https://kept.example/about",
            "confidence": "low",
        },
    )
    assert conflict.json()["review_status"] == "needs_review"
    blocked = await async_client.post(f"/api/v1/crm/enrichment/facts/{conflict.json()['id']}/accept")
    assert blocked.status_code == 409
    company = await async_client.get(f"/api/v1/crm/companies/{company_id}")
    assert company.json()["country"] == "USA"

    rejected = await async_client.post(
        f"/api/v1/crm/enrichment/facts/{second.json()['id']}/reject",
        json={"note": "Wrong city"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["review_status"] == "rejected"
    rejected_again = await async_client.post(f"/api/v1/crm/enrichment/facts/{second.json()['id']}/accept")
    assert rejected_again.status_code == 409
    later = await async_client.post(
        "/api/v1/crm/enrichment/facts",
        json={
            "entity_kind": "company",
            "entity_id": company_id,
            "field_name": "city",
            "value_text": "Dallas",
            "source": "second page",
            "source_url": "https://kept.example/locations",
            "confidence": "low",
        },
    )
    conflicted = await async_client.post(f"/api/v1/crm/enrichment/facts/{later.json()['id']}/accept")
    assert conflicted.status_code == 409
    company = await async_client.get(f"/api/v1/crm/companies/{company_id}")
    assert company.json()["city"] == "Austin"
    broken = await async_client.post(
        "/api/v1/crm/enrichment/facts",
        json={
            "entity_kind": "company",
            "entity_id": company_id,
            "field_name": "employee_count",
            "value_text": "many",
            "source": "public site",
            "source_url": "https://kept.example/about",
            "confidence": "low",
        },
    )
    failed = await async_client.post(f"/api/v1/crm/enrichment/facts/{broken.json()['id']}/accept")
    assert failed.status_code == 422
    company = await async_client.get(f"/api/v1/crm/companies/{company_id}")
    assert company.json()["employee_count"] is None
    blank = await async_client.post(
        "/api/v1/crm/enrichment/facts",
        json={
            "entity_kind": "company",
            "entity_id": company_id,
            "field_name": "website",
            "value_text": "https://kept.example",
            "source": "public site",
            "source_url": " ",
            "confidence": "low",
        },
    )
    assert blank.status_code == 422


async def test_email_checks_do_not_become_primary_email(async_client: AsyncClient):
    created = await async_client.post("/api/v1/crm/people", json={"full_name": "Ada Lovelace", "data_status": "unconfirmed"})
    person_id = created.json()["id"]
    fact = await async_client.post(
        "/api/v1/crm/enrichment/facts",
        json={
            "entity_kind": "person",
            "entity_id": person_id,
            "field_name": "primary_email",
            "value_text": "ada@kept.example",
            "source": "Hunter",
            "source_url": "https://kept.example/team",
            "confidence": "probable",
        },
    )
    assert fact.status_code == 201
    person = await async_client.get(f"/api/v1/crm/people/{person_id}")
    assert person.json()["primary_email"] is None
    assert person.json()["primary_email_status"] == "not_found"
    accepted = await async_client.post(f"/api/v1/crm/enrichment/facts/{fact.json()['id']}/accept")
    assert accepted.status_code == 200
    person = await async_client.get(f"/api/v1/crm/people/{person_id}")
    assert person.json()["primary_email"] == "ada@kept.example"
    assert person.json()["primary_email_status"] == "unknown"
    assert person.json()["data_status"] == "unconfirmed"


async def test_bulk_run_pauses_and_does_not_write_canonical_fields(async_client: AsyncClient):
    first = await async_client.post("/api/v1/crm/companies", json={"name": "One Co"})
    second = await async_client.post("/api/v1/crm/companies", json={"name": "Two Co"})
    created = await async_client.post(
        "/api/v1/crm/enrichment/runs",
        json={"name": "Batch", "company_ids": [first.json()["id"], second.json()["id"]], "tools": [], "allow_paid": False},
    )
    assert created.status_code == 201, created.text
    assert created.json()["estimate"]["allow_paid"] is False
    assert created.json()["estimate"]["within_cap"] is True
    paused = await async_client.post(f"/api/v1/crm/enrichment/runs/{created.json()['id']}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    started = await async_client.post(
        f"/api/v1/crm/enrichment/runs/{created.json()['id']}/start",
        json={"inline": True, "company_ids": [first.json()["id"]]},
    )
    assert started.status_code == 409
    company = await async_client.get(f"/api/v1/crm/companies/{first.json()['id']}")
    assert company.json()["website"] is None
    paid = await async_client.post(
        "/api/v1/crm/enrichment/runs",
        json={"name": "Paid", "company_ids": [first.json()["id"]], "allow_paid": True, "confirm_paid": False},
    )
    assert paid.status_code == 409
    retried = await async_client.post(f"/api/v1/crm/enrichment/runs/{created.json()['id']}/retry")
    assert retried.status_code == 409


def test_mx_lookup_stays_non_valid_when_dns_fails(monkeypatch):
    from app.services import crm_enrichment as service

    monkeypatch.setattr(service, "_query_mx", lambda _domain: (_ for _ in ()).throw(OSError("dns down")))
    assert service._mx_result("kept.example") == "unknown"


def test_hunter_cache_does_not_spend_a_second_credit(db_session, monkeypatch):
    from app.models.crm_foundation import CrmCompany
    from app.services import crm_enrichment as service

    company = CrmCompany(name="Cache Co", data_status="unconfirmed", identification_status="anonymous", general_email_status="not_found")
    db_session.add(company)
    db_session.commit()
    calls = {"count": 0}

    class Found:
        email = "ada@kept.example"

    class FakeHunter:
        def email_finder(self, *, domain, first_name, last_name):
            calls["count"] += 1
            return Found()

    monkeypatch.setattr(service, "get_hunter_provider", lambda _session: FakeHunter())
    run = service.create_run(
        db_session,
        name="Cache",
        companies=[company.id],
        people=[],
        options={"allow_paid": True, "confirm_paid": True, "tools": [], "credit_budget": "34"},
    )
    first = service.collect_hunter_email(db_session, run, domain="kept.example", first_name="Ada", last_name="Lovelace")
    second = service.collect_hunter_email(db_session, run, domain="kept.example", first_name="Ada", last_name="Lovelace")
    assert first == ("ada@kept.example", service.Decimal("1"))
    assert second[0] == "ada@kept.example"
    assert second[1] == 0
    assert calls["count"] == 1
    calls["count"] = 0

    class Exploding:
        def email_finder(self, *, domain, first_name, last_name):
            calls["count"] += 1
            raise TimeoutError("provider timed out")

    monkeypatch.setattr(service, "get_hunter_provider", lambda _session: Exploding())
    before = run.credits_used
    with pytest.raises(TimeoutError):
        service.collect_hunter_email(db_session, run, domain="other.example", first_name="Ada", last_name="Lovelace")
    db_session.refresh(run)
    assert run.credits_used == before
    capped = service.create_run(
        db_session,
        name="Cap",
        companies=[company.id],
        people=[],
        options={"allow_paid": True, "confirm_paid": True, "tools": [], "credit_budget": "0"},
    )
    with pytest.raises(Exception):
        service.collect_hunter_email(db_session, capped, domain="third.example", first_name="Ada", last_name="Lovelace")


def test_runner_stores_tool_facts_without_changing_the_company(db_session):
    from app.models.crm_foundation import CrmCompany
    from app.services.crm_enrichment import create_run, execute_run
    from app.services.crm_enrichment_extract import CitedFact

    company = CrmCompany(name="Tool Co", data_status="unconfirmed", identification_status="confirmed", general_email_status="not_found")
    db_session.add(company)
    db_session.commit()

    def tool(session, run, task):
        return [CitedFact("city", "Austin", "public website", "https://kept.example/about", "probable", "About", "fake")]

    run = create_run(db_session, name="Tools", companies=[company.id], people=[], options={"tools": [], "allow_paid": False})
    execute_run(db_session, run.id, tools=[tool])
    db_session.refresh(company)
    assert company.city is None
    facts = db_session.query(__import__("app.models.crm_enrichment", fromlist=["CrmEnrichmentFact"]).CrmEnrichmentFact).all()
    assert len(facts) == 1
    assert facts[0].review_status == "proposed"
    assert json.loads(facts[0].evidence_json)["excerpt"] == "About"

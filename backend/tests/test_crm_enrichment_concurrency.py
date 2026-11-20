"""PostgreSQL checks for accept races and the Hunter credit reservation."""

from __future__ import annotations

import threading
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

pytest_plugins = ["tests.migration_conftest"]
BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _upgrade(url: str):
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def test_parallel_accept_and_hunter_reservation(clean_migration_db):
    _upgrade(clean_migration_db)
    engine = create_engine(clean_migration_db, pool_size=5, max_overflow=5)
    Session = sessionmaker(bind=engine)
    from fastapi import HTTPException

    from app.models.crm_foundation import CrmCompany
    from app.services import crm_enrichment as enrichment

    seed = Session()
    company = CrmCompany(name="Race Co", data_status="unconfirmed", identification_status="anonymous", general_email_status="not_found")
    seed.add(company)
    seed.commit()
    company_id = company.id
    first = enrichment.create_manual_fact(
        seed, entity_kind="company", entity_id=company_id, field_name="city", value_text="Austin", source="one", source_url="https://kept.example/a", confidence="probable", evidence=None
    )
    second = enrichment.create_manual_fact(
        seed, entity_kind="company", entity_id=company_id, field_name="city", value_text="Dallas", source="two", source_url="https://kept.example/b", confidence="low", evidence=None
    )
    seed.commit()
    fact_ids = [first.id, second.id]
    seed.close()

    results = []

    def accept(fact_id: int):
        session = Session()
        try:
            enrichment.accept_fact(session, fact_id)
            session.commit()
            results.append(200)
        except HTTPException as exc:
            session.rollback()
            results.append(exc.status_code)
        finally:
            session.close()

    threads = [threading.Thread(target=accept, args=(fact_id,)) for fact_id in fact_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [200, 409]
    check = Session()
    saved = check.get(CrmCompany, company_id)
    assert saved.city in {"Austin", "Dallas"}
    assert saved.data_status == "unconfirmed"
    check.close()

    calls = {"count": 0}

    class Found:
        email = "ada@kept.example"

    class FakeHunter:
        def email_finder(self, *, domain, first_name, last_name):
            calls["count"] += 1
            return Found()

    paid = Session()
    run = enrichment.create_run(
        paid,
        name="Cap",
        companies=[company_id],
        people=[],
        options={"allow_paid": True, "confirm_paid": True, "tools": [], "credit_budget": "1"},
    )
    paid.commit()
    run_id = run.id
    paid.close()

    import app.services.crm_enrichment as service

    service.get_hunter_provider = lambda _session: FakeHunter()

    def finder():
        session = Session()
        current = session.get(service.CrmEnrichmentRun, run_id)
        try:
            service.collect_hunter_email(session, current, domain="kept.example", first_name="Ada", last_name="Lovelace")
            results.append("spent")
        except HTTPException as exc:
            results.append(exc.status_code)
        finally:
            session.close()

    results.clear()
    pair = [threading.Thread(target=finder) for _ in range(2)]
    for thread in pair:
        thread.start()
    for thread in pair:
        thread.join()
    assert calls["count"] == 1
    assert results.count("spent") == 1
    assert 409 in results
    final = Session()
    stored = final.get(enrichment.CrmEnrichmentRun, run_id)
    assert stored.credits_used == Decimal("1.00") or stored.credits_used == Decimal("1")
    final.close()
    engine.dispose()

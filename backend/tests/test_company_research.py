from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.company_research.grouping import group_people_results, make_company_research_key, normalize_company_name
from app.company_research.icp import POMVIX_DEFAULT_ICP, icp_from_config
from app.company_research.qualify import qualify_company_mock
from app.company_research.schemas import FetchSummary
from app.core.enums import DiscoveryJobStatus
from app.models.company_research import PeopleSearchCompanyResearchJob, PeopleSearchCompanyResearchResult
from app.models.people_search import PeopleSearchJob, PeopleSearchResult


def test_normalize_company_name_strips_suffix():
    assert "acme" in normalize_company_name("Acme Inc.")


def test_company_key_prefers_domain():
    k1 = make_company_research_key(company_name="Acme", company_domain="acme.com")
    k2 = make_company_research_key(company_name="Other Name", company_domain="acme.com")
    assert k1 == k2 == "dom:acme.com"


def test_ambiguous_names_get_distinct_keys():
    k1 = make_company_research_key(company_name="Atlas", company_domain=None, country="US")
    k2 = make_company_research_key(company_name="Atlas", company_domain=None, country="DE")
    assert k1 != k2


def test_group_people_results(db_session):
    job = PeopleSearchJob(name="t", status=DiscoveryJobStatus.COMPLETED.value, config_json="{}")
    db_session.add(job)
    db_session.flush()
    db_session.add_all(
        [
            PeopleSearchResult(
                job_id=job.id,
                person_key="p1",
                company_name="Acme SaaS",
                company_domain="acme.io",
                lead_score=80,
            ),
            PeopleSearchResult(
                job_id=job.id,
                person_key="p2",
                company_name="Acme SaaS",
                company_domain="acme.io",
                lead_score=70,
            ),
            PeopleSearchResult(
                job_id=job.id,
                person_key="p3",
                company_name="Beta Corp",
                company_domain="beta.com",
                lead_score=60,
            ),
        ]
    )
    db_session.commit()
    rows = db_session.execute(select(PeopleSearchResult).where(PeopleSearchResult.job_id == job.id)).scalars().all()
    groups = group_people_results(rows)
    assert len(groups) == 2
    acme = next(g for g in groups if g.company_domain == "acme.io")
    assert len(acme.person_result_ids) == 2


def test_icp_from_config_defaults():
    icp = icp_from_config({})
    assert icp["id"] == POMVIX_DEFAULT_ICP["id"]
    assert icp["scoring_weights"]["business_model_and_product_fit"] == 25


def test_mock_qualification_separates_person_score():
    os.environ["POMLEAD_MOCK_COMPANY_RESEARCH"] = "1"
    fetch = FetchSummary(
        pages_fetched=["https://example.com"],
        text_snippets=["We build a B2B SaaS platform for startups"],
    )
    out = qualify_company_mock(
        company_name="Example",
        domain="example.com",
        fetch_summary=fetch,
        icp=icp_from_config({}),
        needs_review=False,
    )
    assert 0 <= out.company_fit_score <= 100
    assert out.qualification in ("strong_fit", "potential_fit", "weak_fit", "not_a_fit", "needs_review")
    person_score = 95
    assert person_score != out.company_fit_score


def test_research_job_model_persist(db_session):
    ps = PeopleSearchJob(name="j", status=DiscoveryJobStatus.COMPLETED.value, config_json='{"auto_company_research": true}')
    db_session.add(ps)
    db_session.flush()
    rj = PeopleSearchCompanyResearchJob(people_search_job_id=ps.id, status="completed", total_companies=1)
    db_session.add(rj)
    db_session.flush()
    rr = PeopleSearchCompanyResearchResult(
        research_job_id=rj.id,
        company_key="dom:acme.com",
        original_name="Acme",
        research_status="completed",
        qualification="potential_fit",
        company_fit_score=58,
        qualification_json=json.dumps({"company_fit_score": 58}),
        evidence_json=json.dumps([]),
    )
    db_session.add(rr)
    db_session.flush()
    pr = PeopleSearchResult(
        job_id=ps.id,
        person_key="x",
        company_name="Acme",
        company_domain="acme.com",
        company_research_key="dom:acme.com",
        company_research_result_id=rr.id,
        lead_score=88,
    )
    db_session.add(pr)
    db_session.commit()
    assert pr.lead_score == 88
    assert rr.company_fit_score == 58

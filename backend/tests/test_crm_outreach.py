import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from httpx import AsyncClient

from app.models.crm_foundation import CrmCompany, CrmCompanyPerson, CrmPerson
from app.models.crm_outreach import CrmOutreachMessage, CrmOutreachStatusEvent
from app.schemas.crm_outreach import OutreachCompanyCreate, SelectionIn
from app.services import crm_outreach


def _selection(**kwargs) -> SelectionIn:
    return SelectionIn(**kwargs)


def test_bulk_generation_is_personal_and_keeps_history(db_session):
    employer = CrmCompany(name="Acme Pumps", description="Industrial pumps", data_status="unconfirmed", identification_status="anonymous")
    other = CrmCompany(name="North Grid", description="Energy software", data_status="unconfirmed", identification_status="anonymous")
    db_session.add_all([employer, other])
    db_session.flush()
    ada = CrmPerson(full_name="Ada North", job_title="CTO", description="Runs platform engineering", linkedin_url="https://www.linkedin.com/in/ada-north", primary_email_status="not_found", data_status="unconfirmed", country="Sweden")
    bev = CrmPerson(full_name="Bev South", job_title="Founder", description="Builds energy tools", linkedin_url="https://www.linkedin.com/in/bev-south", primary_email_status="not_found", data_status="unconfirmed", country="Norway")
    hidden = CrmPerson(full_name="No Profile", job_title="Advisor", linkedin_url=None, primary_email_status="not_found", data_status="unconfirmed")
    db_session.add_all([ada, bev, hidden])
    db_session.flush()
    db_session.add_all([
        CrmCompanyPerson(company_id=employer.id, person_id=ada.id, job_title="CTO", relationship_type="CURRENT", is_current=True, dedupe_key=f"{employer.id}-{ada.id}"),
        CrmCompanyPerson(company_id=other.id, person_id=bev.id, job_title="Founder", relationship_type="CURRENT", is_current=True, dedupe_key=f"{other.id}-{bev.id}"),
    ])
    outreach = crm_outreach.create_company(db_session, OutreachCompanyCreate(name="Pomvix outreach", description="AI services", outreach_instructions="Mention only real experience."))
    other_outreach = crm_outreach.create_company(db_session, OutreachCompanyCreate(name="Second workspace"))
    crm_outreach.add_people(db_session, outreach.id, [ada.id, bev.id, hidden.id])
    crm_outreach.add_people(db_session, other_outreach.id, [ada.id])

    verified = _selection(mode="matching", linkedin="verified")
    assert crm_outreach.selection_summary(db_session, outreach.id, verified)["selected"] == 2
    assert crm_outreach.selection_summary(db_session, outreach.id, _selection(mode="page", page_size=1))["selected"] == 1
    assert crm_outreach.selection_summary(db_session, outreach.id, _selection(mode="matching", linkedin="unverified"))["selected"] == 1

    prompts = []
    calls = {"count": 0}

    def complete(system, user):
        calls["count"] += 1
        prompts.append(user)
        payload = json.loads(user)
        if calls["count"] == 2:
            raise RuntimeError("temporary provider error")
        return f"Hello {payload['person']['name']}, I noticed your work."

    job = crm_outreach.create_job(db_session, outreach.id, verified)
    crm_outreach.execute_job(db_session, job.id, complete=complete)
    db_session.refresh(job)
    assert job.generated_count == 1
    assert job.failed_count == 1
    assert job.pending_count == 0
    saved = db_session.query(CrmOutreachMessage).filter_by(is_current=True).all()
    assert len(saved) == 1
    assert "Ada North" in saved[0].body

    def recover(system, user):
        payload = json.loads(user)
        return f"Hello {payload['person']['name']}, following up on your company."

    retried = crm_outreach.retry_failed(db_session, job.id, inline=False)
    crm_outreach.execute_job(db_session, retried.id, complete=recover)
    db_session.refresh(retried)
    assert retried.generated_count == 2
    assert retried.failed_count == 0
    bodies = [row.body for row in db_session.query(CrmOutreachMessage).filter_by(is_current=True).all()]
    assert len(bodies) == 2
    assert len(set(bodies)) == 2
    assert any("Ada North" in item for item in prompts)
    assert any("Bev South" in item for item in prompts)
    assert any("Acme Pumps" in item for item in prompts)
    assert any("North Grid" in item for item in prompts)

    skipped = crm_outreach.create_job(db_session, outreach.id, verified)
    assert skipped.total == 0
    assert skipped.skipped_count == 2
    regenerated = crm_outreach.create_job(db_session, outreach.id, _selection(mode="matching", regenerate=True))
    crm_outreach.execute_job(db_session, regenerated.id, complete=recover)
    versions = db_session.query(CrmOutreachMessage).all()
    assert any(row.is_current is False for row in versions)
    assert sum(1 for row in versions if row.is_current) == 2

    member = next(row for row in outreach.members if row.person_id == ada.id)
    crm_outreach.set_status(db_session, member.id, "do_not_contact")
    blocked = crm_outreach.create_job(db_session, outreach.id, _selection(mode="ids", person_ids=[ada.id], regenerate=True))
    assert blocked.total == 0
    events = db_session.query(CrmOutreachStatusEvent).filter_by(member_id=member.id).all()
    assert events[-1].status == "do_not_contact"

    other_job = crm_outreach.create_job(db_session, other_outreach.id, _selection(mode="matching", regenerate=True))
    crm_outreach.execute_job(db_session, other_job.id, complete=recover)
    isolated = db_session.query(CrmOutreachMessage).all()
    by_company = {}
    for row in isolated:
        db_session.refresh(row)
        by_company.setdefault(row.member.outreach_company_id, 0)
        if row.is_current and row.kind == "outreach":
            by_company[row.member.outreach_company_id] += 1
    assert by_company[outreach.id] == 2
    assert by_company[other_outreach.id] == 1


def test_followups_skip_closed_conversations(db_session):
    person = CrmPerson(full_name="Cara West", linkedin_url="https://www.linkedin.com/in/cara-west", primary_email_status="not_found", data_status="unconfirmed")
    db_session.add(person)
    db_session.flush()
    outreach = crm_outreach.create_company(
        db_session,
        OutreachCompanyCreate(name="Follow ups", followup_enabled=True, followup_stages=2, followup_days=[3, 5]),
    )
    crm_outreach.add_people(db_session, outreach.id, [person.id])
    member = outreach.members[0]
    crm_outreach._store_message(db_session, member, "outreach", 0, "Hello Cara West", source="ai")
    crm_outreach.set_status(db_session, member.id, "connected")
    event = db_session.query(CrmOutreachStatusEvent).one()
    event.created_at = datetime.now(timezone.utc) - timedelta(days=4)
    db_session.flush()
    assert crm_outreach.followup_due(db_session, outreach, member) == 1
    crm_outreach.set_status(db_session, member.id, "replied")
    assert crm_outreach.followup_due(db_session, outreach, member) is None
    crm_outreach.set_status(db_session, member.id, "do_not_contact")
    assert crm_outreach.followup_due(db_session, outreach, member) is None


@pytest.mark.asyncio
async def test_outreach_api_filters_selection_and_open(async_client: AsyncClient):
    created = await async_client.post("/api/v1/crm/outreach/companies", json={"name": "Workspace", "outreach_instructions": "Be specific."})
    assert created.status_code == 201, created.text
    outreach_id = created.json()["id"]
    verified = await async_client.post("/api/v1/crm/people", json={"full_name": "Vera Link", "linkedin_url": "https://www.linkedin.com/in/vera", "country": "Sweden"})
    missing = await async_client.post("/api/v1/crm/people", json={"full_name": "Una Missing"})
    await async_client.post(f"/api/v1/crm/outreach/companies/{outreach_id}/people", json={"person_ids": [verified.json()["id"], missing.json()["id"]]})
    listed = await async_client.get(f"/api/v1/crm/outreach/companies/{outreach_id}/people?page_size=1")
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["linkedin_verified"] is True
    matching = await async_client.post(f"/api/v1/crm/outreach/companies/{outreach_id}/selection", json={"mode": "matching", "linkedin": "verified"})
    assert matching.json() == {"selected": 1, "eligible": 1, "skipped": 0}
    page = await async_client.post(f"/api/v1/crm/outreach/companies/{outreach_id}/selection", json={"mode": "page", "page_size": 1, "linkedin": "any"})
    assert page.json()["selected"] == 1
    everyone = await async_client.post(f"/api/v1/crm/outreach/companies/{outreach_id}/selection", json={"mode": "matching", "linkedin": "any"})
    assert everyone.json()["selected"] == 2
    assert everyone.json()["eligible"] == 1
    member_id = listed.json()["items"][0]["id"]
    opened = await async_client.post(f"/api/v1/crm/outreach/members/{member_id}/open-linkedin")
    assert opened.json()["status"] == "connection_requested"
    assert opened.json()["linkedin_url"].endswith("/vera")
    changed = await async_client.post(f"/api/v1/crm/outreach/members/{member_id}/status", json={"status": "first_message_sent"})
    assert changed.json()["status"] == "first_message_sent"
    second = await async_client.post("/api/v1/crm/outreach/companies", json={"name": "Other"})
    empty = await async_client.get(f"/api/v1/crm/outreach/companies/{second.json()['id']}/people?linkedin=any")
    assert empty.json()["total"] == 0


def test_outreach_member_sort_whitelist(db_session):
    outreach = crm_outreach.create_company(db_session, OutreachCompanyCreate(name="Sort"))
    zed = CrmPerson(full_name="Zed", linkedin_url="https://www.linkedin.com/in/zed", primary_email_status="not_found", data_status="unconfirmed", country="Zambia")
    amy = CrmPerson(full_name="Amy", linkedin_url="https://www.linkedin.com/in/amy", primary_email_status="not_found", data_status="unconfirmed", country="Austria")
    db_session.add_all([zed, amy])
    db_session.flush()
    crm_outreach.add_people(db_session, outreach.id, [zed.id, amy.id])
    rows = crm_outreach.resolve_members(db_session, outreach.id, _selection(mode="matching", linkedin="any"))
    by_name = crm_outreach.sort_members(db_session, rows, sort="name", direction="asc")
    assert by_name[0].person.full_name == "Amy"
    with pytest.raises(HTTPException):
        crm_outreach.sort_members(db_session, rows, sort="unknown", direction="asc")


def test_queue_outreach_job_commits_before_dispatch(db_session, monkeypatch):
    outreach = crm_outreach.create_company(db_session, OutreachCompanyCreate(name="Queue", outreach_instructions="Hello."))
    person = CrmPerson(
        full_name="Queue Pat",
        linkedin_url="https://www.linkedin.com/in/queue-pat",
        primary_email_status="not_found",
        data_status="unconfirmed",
    )
    db_session.add(person)
    db_session.flush()
    crm_outreach.add_people(db_session, outreach.id, [person.id])
    job = crm_outreach.create_job(db_session, outreach.id, _selection(mode="matching", linkedin="any"))
    seen = {"visible": False}

    class _Result:
        id = "celery-task-id"

    def _delay(job_id: int):
        row = db_session.get(__import__("app.models.crm_outreach", fromlist=["CrmOutreachJob"]).CrmOutreachJob, job_id)
        seen["visible"] = row is not None
        return _Result()

    monkeypatch.setattr("app.tasks.crm_outreach.run_outreach_job.delay", _delay)
    queued = crm_outreach.queue_outreach_job(db_session, job)
    assert seen["visible"] is True
    assert queued.status == "queued"
    assert queued.celery_task_id == "celery-task-id"


def test_open_linkedin_logs_each_visit(db_session):
    outreach = crm_outreach.create_company(
        db_session,
        OutreachCompanyCreate(name="Opens", mark_open_as_reached=False),
    )
    person = CrmPerson(
        full_name="Repeat Open",
        linkedin_url="https://www.linkedin.com/in/repeat",
        primary_email_status="not_found",
        data_status="unconfirmed",
    )
    db_session.add(person)
    db_session.flush()
    crm_outreach.add_people(db_session, outreach.id, [person.id])
    member = outreach.members[0]
    crm_outreach.open_linkedin(db_session, member.id)
    crm_outreach.open_linkedin(db_session, member.id)
    events = db_session.query(CrmOutreachStatusEvent).filter_by(member_id=member.id, source="linkedin_open").all()
    assert len(events) == 2

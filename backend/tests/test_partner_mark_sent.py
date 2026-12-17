"""Marking a message as sent by hand: status, sender, stage, last contact and the next follow-up date."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models.partner_agencies import AgencyActivity, OutreachMessage, PartnerSettings
from app.schemas.partner_agencies import AgencyCreate, ContactIn
from app.services import partner_agencies as agencies
from app.services import partner_generation as gen

SENT = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)


def _setup(session, *, stage="researched", contact_email=None, **message):
    agency = agencies.create_agency(session, AgencyCreate(
        name="Northwind", website="northwind.example", general_email="hello@northwind.example",
        contacts=[ContactIn(full_name="Ann Lee", email=contact_email)],
    ))
    agency.stage = stage
    data = dict(agency_id=agency.id, contact_id=agency.contacts[0].id, channel="email", sequence_step="initial",
                subject="Development for your designs", body="Hi Ann,\n\nBody", status="draft", warnings=[])
    data.update(message)
    row = OutreachMessage(**data)
    session.add(row)
    session.flush()
    return agency, row


def test_initial_email_marked_sent_moves_the_agency_and_plans_follow_up_1(db_session):
    agency, message = _setup(db_session)
    gen.mark_sent_manually(db_session, message, SENT, " yuri@example.com ")
    assert message.status == "sent" and message.sent_at == SENT and message.sender_mailbox == "yuri@example.com"
    assert agency.stage == "contacted"
    assert agency.last_contacted_at == SENT
    assert agency.next_action_at == SENT + timedelta(days=5)  # default follow-up 1 interval
    activity = db_session.scalars(select(AgencyActivity).where(AgencyActivity.type == "email_sent")).one()
    assert activity.payload["from"] == "yuri@example.com" and activity.payload["to"] == "hello@northwind.example"
    assert activity.payload["manual"] is True and activity.payload["message_id"] == message.id
    assert activity.text == "Development for your designs"


def test_follow_up_interval_comes_from_settings(db_session):
    db_session.add(PartnerSettings(config={"follow_up_intervals": {"follow_up_1": 4, "follow_up_2": 9}}))
    agency, message = _setup(db_session, stage="contacted", sequence_step="follow_up_1")
    gen.mark_sent_manually(db_session, message, SENT, "yuri@example.com")
    assert agency.stage == "follow_up_1_sent"
    assert agency.next_action_at == SENT + timedelta(days=9)  # follow-up 2 comes 9 days after follow-up 1


def test_stage_never_moves_back(db_session):
    agency, message = _setup(db_session, stage="replied")
    gen.mark_sent_manually(db_session, message, SENT, "yuri@example.com")
    assert agency.stage == "replied" and message.status == "sent"


def test_email_needs_a_sender_address_and_a_past_date(db_session):
    _, message = _setup(db_session)
    with pytest.raises(HTTPException) as exc:
        gen.mark_sent_manually(db_session, message, SENT, "not-an-address")
    assert exc.value.status_code == 422
    with pytest.raises(HTTPException):
        gen.mark_sent_manually(db_session, message, datetime.now(timezone.utc) + timedelta(days=1), "yuri@example.com")
    assert message.status == "draft"


def test_only_drafts_and_approved_messages_can_be_marked(db_session):
    _, message = _setup(db_session, status="sent")
    with pytest.raises(HTTPException) as exc:
        gen.mark_sent_manually(db_session, message, SENT, "yuri@example.com")
    assert exc.value.status_code == 409


def test_linkedin_needs_no_sender_and_keeps_next_action(db_session):
    agency, message = _setup(db_session, channel="linkedin_note", subject=None)
    planned = datetime(2027, 1, 5, tzinfo=timezone.utc)
    agency.next_action_at = planned
    gen.mark_sent_manually(db_session, message, None, "ignored@example.com")
    assert message.status == "sent" and message.sender_mailbox is None
    assert agency.stage == "contacted" and agency.next_action_at == planned
    assert db_session.scalars(select(AgencyActivity).where(AgencyActivity.type == "linkedin_request_sent")).one()


@pytest.mark.asyncio
async def test_mark_sent_api_and_interval_settings(async_client):
    created = (await async_client.post("/api/v1/partner-agencies", json={
        "name": "A", "website": "a.example", "general_email": "hi@a.example",
    })).json()
    settings = (await async_client.get("/api/v1/partner-agencies/settings")).json()
    assert settings["follow_up_intervals"] == {"follow_up_1": 5, "follow_up_2": 7}
    bad = await async_client.put("/api/v1/partner-agencies/settings", json={"follow_up_intervals": {"follow_up_1": 0}})
    assert bad.status_code == 422
    missing = await async_client.post("/api/v1/partner-agencies/messages/999999/mark-sent", json={"from_address": "y@example.com"})
    assert missing.status_code == 404
    assert created["id"]

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models.partner_agencies import AgencyActivity, AgencyContact, OutreachMessage, PartnerAgency
from app.schemas.partner_agencies import AgencyCreate, AgencyUpdate, ContactIn
from app.services import partner_agencies as svc


def _create(session, **overrides) -> PartnerAgency:
    data = {"name": "Acme Studio", "website": "acme.example"}
    data.update(overrides)
    agency = svc.create_agency(session, AgencyCreate(**data))
    session.commit()
    return agency


# ---------------------------------------------------------------- create & defaults


def test_create_normalizes_website_and_defaults_timezone(db_session):
    agency = _create(db_session, website="https://www.Acme.example/", country="us")
    assert agency.domain == "acme.example"
    assert agency.website == "https://www.Acme.example/"
    assert agency.country == "US"
    assert agency.timezone == "America/New_York"
    assert agency.stage == "new"
    assert agency.email_outreach_allowed is True


def test_no_country_is_restricted_by_default(db_session):
    assert svc.get_config(db_session)["restricted_email_countries"] == []
    agency = _create(db_session, country="DE")
    assert agency.email_outreach_allowed is True


def test_restricted_country_can_be_overridden_explicitly(db_session):
    svc.update_config(db_session, {"restricted_email_countries": ["DE"]})
    agency = _create(db_session, country="DE", email_outreach_allowed=True)
    assert agency.email_outreach_allowed is True


def test_restricted_countries_come_from_settings(db_session):
    svc.update_config(db_session, {"restricted_email_countries": ["US"]})
    assert _create(db_session, country="US").email_outreach_allowed is False
    assert _create(db_session, website="b.example", country="DE").email_outreach_allowed is True


def test_country_change_recomputes_email_default_and_timezone(db_session):
    svc.update_config(db_session, {"restricted_email_countries": ["NL"]})
    agency = _create(db_session, country="US")
    svc.update_agency(db_session, agency, AgencyUpdate(country="NL"))
    assert agency.email_outreach_allowed is False
    assert agency.timezone == "Europe/Amsterdam"


def test_duplicate_website_is_rejected(db_session):
    _create(db_session, website="https://acme.example")
    with pytest.raises(HTTPException) as err:
        _create(db_session, name="Other", website="http://www.acme.example/about")
    assert err.value.status_code == 409


def test_invalid_enum_values_are_rejected():
    with pytest.raises(ValueError):
        AgencyCreate(name="A", website="a.example", platforms=["Wix"])
    with pytest.raises(ValueError):
        AgencyCreate(name="A", website="a.example", country="USA")
    with pytest.raises(ValueError):
        AgencyCreate(name="A", website="a.example", timezone="Mars/Base")


# ---------------------------------------------------------------- contacts


def test_first_contact_becomes_primary(db_session):
    agency = _create(
        db_session,
        contacts=[ContactIn(full_name="Ann", role="CEO"), ContactIn(full_name="Bob", email="BOB@acme.example")],
    )
    primaries = [contact.full_name for contact in agency.contacts if contact.is_primary]
    assert primaries == ["Ann"]
    assert agency.contacts[1].email == "bob@acme.example"


def test_two_primary_contacts_are_rejected(db_session):
    with pytest.raises(HTTPException):
        _create(
            db_session,
            contacts=[ContactIn(full_name="Ann", is_primary=True), ContactIn(full_name="Bob", is_primary=True)],
        )


def test_contact_sync_updates_creates_deletes_and_moves_primary(db_session):
    agency = _create(db_session, contacts=[ContactIn(full_name="Ann"), ContactIn(full_name="Bob")])
    ann, bob = agency.contacts
    svc.update_agency(
        db_session,
        agency,
        AgencyUpdate(contacts=[ContactIn(id=bob.id, full_name="Bobby", is_primary=True), ContactIn(full_name="Cid")]),
    )
    db_session.commit()
    rows = db_session.scalars(select(AgencyContact).where(AgencyContact.agency_id == agency.id).order_by(AgencyContact.id)).all()
    assert [(row.full_name, row.is_primary) for row in rows] == [("Bobby", True), ("Cid", False)]
    assert db_session.get(AgencyContact, ann.id) is None


def test_deleting_primary_contact_promotes_next(db_session):
    agency = _create(db_session, contacts=[ContactIn(full_name="Ann"), ContactIn(full_name="Bob")])
    svc.delete_contact(db_session, agency.contacts[0])
    assert [(c.full_name, c.is_primary) for c in agency.contacts] == [("Bob", True)]


# ---------------------------------------------------------------- stage & activity


def test_manual_stage_change_is_logged(db_session):
    agency = _create(db_session)
    assert svc.change_stage(db_session, agency, "researched", note="Has description") is True
    assert svc.change_stage(db_session, agency, "researched") is False
    rows = db_session.scalars(select(AgencyActivity).where(AgencyActivity.agency_id == agency.id)).all()
    assert len(rows) == 1
    assert rows[0].type == "stage_change"
    assert rows[0].payload == {"from": "new", "to": "researched", "source": "manual"}
    assert rows[0].text == "Has description"


def test_stage_change_via_update_is_logged(db_session):
    agency = _create(db_session)
    svc.update_agency(db_session, agency, AgencyUpdate(stage="not_now"))
    types = [row.type for row in db_session.scalars(select(AgencyActivity)).all()]
    assert agency.stage == "not_now"
    assert types == ["stage_change"]


def test_unknown_stage_is_rejected(db_session):
    agency = _create(db_session)
    with pytest.raises(HTTPException):
        svc.change_stage(db_session, agency, "won")


def test_call_booked_event_moves_stage(db_session):
    agency = _create(db_session, contacts=[ContactIn(full_name="Ann")])
    svc.log_event(db_session, agency, "call_booked", "Thu 3pm", agency.contacts[0].id)
    assert agency.stage == "call_booked"
    rows = db_session.scalars(select(AgencyActivity).order_by(AgencyActivity.id)).all()
    assert [row.type for row in rows] == ["call_booked", "stage_change"]
    assert rows[1].payload["source"] == "call_booked"


def test_empty_note_is_rejected(db_session):
    agency = _create(db_session)
    with pytest.raises(HTTPException):
        svc.log_event(db_session, agency, "note", "  ", None)


def test_bulk_stage_counts_only_real_changes(db_session):
    a = _create(db_session)
    b = _create(db_session, website="b.example", stage="researched")
    assert svc.bulk_change_stage(db_session, [a.id, b.id], "researched") == 1


# ---------------------------------------------------------------- list & filters


def _ids(session, **filters):
    items, total = svc.list_page(session, svc.AgencyFilters(**filters), 1, 50)
    assert total == len(items)
    return sorted(item.name for item in items)


def test_filters_and_search(db_session):
    now = datetime.now(timezone.utc)
    _create(db_session, name="Alpha", website="alpha.example", country="US", platforms=["Webflow"], priority="A",
            next_action_at=now - timedelta(days=1), contacts=[ContactIn(full_name="Zoe Quill", email="zoe@alpha.example")])
    _create(db_session, name="Beta", website="beta.example", country="DE", platforms=["WordPress", "Shopify"], priority="B", email_outreach_allowed=False,
            next_action_at=now + timedelta(days=3))
    _create(db_session, name="Gamma", website="gamma.example", country="GB", stage="contacted")

    assert _ids(db_session, platform="Webflow") == ["Alpha"]
    assert _ids(db_session, platform="Shopify") == ["Beta"]
    assert _ids(db_session, country=["us", "GB"]) == ["Alpha", "Gamma"]
    assert _ids(db_session, priority="B") == ["Beta"]
    assert _ids(db_session, stage=["contacted"]) == ["Gamma"]
    assert _ids(db_session, action_due=True) == ["Alpha"]
    assert _ids(db_session, email_blocked=True) == ["Beta"]
    assert _ids(db_session, q="quill") == ["Alpha"]
    assert _ids(db_session, q="gamma.ex") == ["Gamma"]


def test_list_item_shows_primary_contact_and_message_counts(db_session):
    agency = _create(db_session, contacts=[ContactIn(full_name="Ann", role="Founder"), ContactIn(full_name="Bob")])
    for status in ("draft", "draft", "sent", "approved"):
        db_session.add(OutreachMessage(agency_id=agency.id, channel="email", sequence_step="initial", body="Hi", status=status, warnings=[]))
    db_session.commit()
    item = svc.list_items(db_session, [agency])[0]
    assert item.primary_contact.full_name == "Ann"
    assert (item.drafts_count, item.sent_count, item.contacts_count) == (2, 1, 2)


def test_sort_by_stage_follows_funnel_order(db_session):
    _create(db_session, name="Late", website="late.example", stage="partner")
    _create(db_session, name="Early", website="early.example", stage="new")
    items, _ = svc.list_page(db_session, svc.AgencyFilters(sort="stage", direction="asc"), 1, 10)
    assert [item.name for item in items] == ["Early", "Late"]


# ---------------------------------------------------------------- delete & CSV


def test_delete_removes_contacts_messages_and_activity(db_session):
    agency = _create(db_session, contacts=[ContactIn(full_name="Ann")])
    db_session.add(OutreachMessage(agency_id=agency.id, contact_id=agency.contacts[0].id, channel="email",
                                   sequence_step="initial", body="Hi", warnings=[]))
    svc.change_stage(db_session, agency, "researched")
    db_session.commit()
    assert svc.delete_agencies(db_session, [agency.id]) == 1
    db_session.commit()
    for model in (PartnerAgency, AgencyContact, OutreachMessage, AgencyActivity):
        assert db_session.scalars(select(model)).all() == []


def test_csv_roundtrip_and_contact_rows(db_session):
    raw = (
        "name,website,country,platforms,priority,contact_name,contact_role,contact_email\n"
        "Acme,acme.example,US,webflow;HubSpot,A,Ann,CEO,ann@acme.example\n"
        "Acme,https://www.acme.example,,,,Bob,Founder,bob@acme.example\n"
        "Acme,acme.example,,,,Bob,Founder,bob@acme.example\n"
        ",,,,,,,\n"
        "Broken,acme2.example,USA,,,,,\n"
    ).encode()
    result = svc.import_csv(db_session, raw)
    db_session.commit()
    assert (result["created"], result["updated"], result["skipped"]) == (1, 1, 1)
    assert [error["row"] for error in result["errors"]] == [5, 6]
    agency = db_session.scalar(select(PartnerAgency))
    assert agency.platforms == ["Webflow", "HubSpot"]
    assert [c.full_name for c in agency.contacts] == ["Ann", "Bob"]

    exported = svc.export_csv(db_session, svc.AgencyFilters())
    lines = exported.strip().splitlines()
    assert lines[0].startswith("name,website,")
    assert len(lines) == 3  # one row per contact


def test_csv_export_neutralizes_formulas(db_session):
    _create(db_session, name="=HYPERLINK(1)")
    exported = svc.export_csv(db_session, svc.AgencyFilters())
    assert "'=HYPERLINK(1)" in exported


# ---------------------------------------------------------------- API smoke


@pytest.mark.asyncio
async def test_api_create_detail_and_stage(async_client):
    response = await async_client.post(
        "/api/v1/partner-agencies",
        json={"name": "Acme", "website": "acme.example", "country": "IT", "contacts": [{"full_name": "Ann", "role": "CEO"}]},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["email_outreach_allowed"] is True
    assert body["email_restricted_country"] is False
    assert body["contacts"][0]["is_primary"] is True

    duplicate = await async_client.post("/api/v1/partner-agencies", json={"name": "Again", "website": "www.acme.example"})
    assert duplicate.status_code == 409

    staged = await async_client.post(f"/api/v1/partner-agencies/{body['id']}/stage", json={"stage": "researched"})
    assert staged.json()["stage"] == "researched"
    assert staged.json()["activities"][0]["type"] == "stage_change"

    listing = await async_client.get("/api/v1/partner-agencies", params={"stage": "researched"})
    assert listing.json()["total"] == 1

    meta = await async_client.get("/api/v1/partner-agencies/meta")
    assert meta.json()["restricted_email_countries"] == []

    deleted = await async_client.post("/api/v1/partner-agencies/bulk/delete", json={"ids": [body["id"]]})
    assert deleted.json() == {"deleted": 1}


# ---------------------------------------------------------------- partnership interest


def test_partnership_interest_changes_are_logged(db_session):
    agency = _create(db_session, partnership_interest=["referral"])
    svc.update_agency(db_session, agency, AgencyUpdate(partnership_interest=["white_label", "referral"], partnership_notes="Wants 15%"))
    svc.update_agency(db_session, agency, AgencyUpdate(partnership_notes="Notes only"))  # no interest change, no entry
    db_session.commit()
    rows = db_session.scalars(
        select(AgencyActivity).where(AgencyActivity.type == "partnership_change").order_by(AgencyActivity.id)
    ).all()
    assert [row.payload for row in rows] == [
        {"from": [], "to": ["referral"]},
        {"from": ["referral"], "to": ["white_label", "referral"]},
    ]
    assert rows[1].text == "Partnership interest: Referral → White-label, Referral"
    assert agency.partnership_notes == "Notes only"


def test_partnership_interest_is_checked_against_settings(db_session):
    agency = _create(db_session)
    with pytest.raises(HTTPException) as exc:
        svc.update_agency(db_session, agency, AgencyUpdate(partnership_interest=["equity"]))
    assert exc.value.status_code == 422
    svc.update_agency(db_session, agency, AgencyUpdate(partnership_interest=["unknown", "referral"]))
    assert agency.partnership_interest == ["referral"]  # a real answer replaces "unknown"
    svc.update_agency(db_session, agency, AgencyUpdate(partnership_interest=["unknown"]))
    assert agency.partnership_interest == ["unknown"]


def test_partnership_filter(db_session):
    _create(db_session, name="R", website="r.example", partnership_interest=["referral"])
    _create(db_session, name="W", website="w.example", partnership_interest=["white_label"])
    _create(db_session, name="N", website="n.example")
    names = lambda value: sorted(  # noqa: E731
        item.name for item in svc.list_page(db_session, svc.AgencyFilters(partnership=value), 1, 50)[0]
    )
    assert names("referral") == ["R"]
    assert names("white_label") == ["W"]
    assert names("none") == ["N"]


def test_csv_carries_partnership_fields(db_session):
    _create(db_session, partnership_interest=["referral"], partnership_notes="Intro via email")
    text = svc.export_csv(db_session, svc.AgencyFilters())
    assert "partnership_interest" in text.splitlines()[0] and "referral" in text and "Intro via email" in text
    svc.delete_agencies(db_session, [row.id for row in db_session.scalars(select(PartnerAgency)).all()])
    result = svc.import_csv(db_session, text.replace("referral", "referral;equity").encode())
    assert result["created"] == 1 and not result["errors"]
    agency = db_session.scalar(select(PartnerAgency))
    assert agency.partnership_interest == ["referral"]  # unknown keys are dropped on import

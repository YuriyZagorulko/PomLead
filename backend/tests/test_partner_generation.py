import json
import re
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.ai.providers.base import AgentResult, GenerateOptions
from app.ai.providers.claude_code_provider import (
    ClaudeCodeProvider,
    ClaudeCodeSettings,
    MockClaudeCodeProvider,
    claude_model,
    parse_cli_output,
)
from app.ai.providers.cursor_provider import CursorProvider
from app.ai.providers.errors import AIProviderError
from app.ai.structured import extract_json, validate
from app.database import Base
from app.models.partner_agencies import OutreachMessage, PartnerAgency, PartnerGenerationJob
from app.schemas.partner_agencies import AgencyCreate, ContactIn
from app.services import partner_agencies as agencies
from app.services import partner_generation as gen
from app.services.partner_prompt import (
    OPT_OUT_LINE,
    build_prompt,
    check_message,
    count_links,
    is_blocking,
    message_schema,
)

# ---------------------------------------------------------------- Claude Code output parsing


def _cli(**fields) -> str:
    data = {"type": "result", "subtype": "success", "is_error": False, "result": "", "total_cost_usd": 0.0123}
    data.update(fields)
    return json.dumps(data)


def test_parse_success_with_structured_output():
    result = parse_cli_output(exit_code=0, stdout=_cli(structured_output={"variants": []}), expect_structured=True)
    assert result.ok
    assert result.structured == {"variants": []}
    assert result.cost_usd == pytest.approx(0.0123)


def test_parse_missing_structured_output_is_an_error():
    result = parse_cli_output(exit_code=0, stdout=_cli(result="I can't help with that."), expect_structured=True)
    assert not result.ok
    assert result.error_code == "no_structured_output"
    assert "I can't help with that." in result.error
    assert result.cost_usd == pytest.approx(0.0123)


def test_parse_text_mode_does_not_need_structured_output():
    result = parse_cli_output(exit_code=0, stdout=_cli(result="POMLEAD_OK"), expect_structured=False)
    assert result.ok and result.text == "POMLEAD_OK"


def test_parse_is_error_and_error_subtype():
    result = parse_cli_output(exit_code=1, stdout=_cli(is_error=True, subtype="error_max_budget_usd", result=None), expect_structured=True)
    assert not result.ok
    assert result.error_code == "error_max_budget_usd"


def test_parse_is_error_with_success_subtype_uses_generic_code():
    # Seen from the real CLI on an invalid API key: subtype "success", is_error true, exit code 1.
    result = parse_cli_output(exit_code=1, stdout=_cli(is_error=True, result="Invalid API key"), expect_structured=True)
    assert not result.ok
    assert result.error_code == "agent_error"
    assert "Invalid API key" in result.error


def test_parse_nonzero_exit_with_success_json_is_an_error():
    result = parse_cli_output(exit_code=2, stdout=_cli(structured_output={"a": 1}), expect_structured=True)
    assert not result.ok


def test_parse_non_json_output_and_redaction():
    secret = "sk-ant-api03-SECRETSECRET"
    result = parse_cli_output(exit_code=1, stdout="", stderr=f"Invalid API key {secret}", expect_structured=True, secrets=(secret,))
    assert not result.ok
    assert result.error_code == "cli_error"
    assert secret not in result.error
    assert "[redacted]" in result.error


def test_parse_timeout():
    result = parse_cli_output(exit_code=None, stdout="", expect_structured=True, timed_out=True)
    assert result.error_code == "timeout"


def test_claude_settings_defaults_and_bounds():
    assert ClaudeCodeSettings.from_config({}).auth_mode == "oauth_token"
    settings = ClaudeCodeSettings.from_config({"claude_auth_mode": "api_key", "timeout_sec": 5000, "max_budget_usd": "0.5"})
    assert (settings.auth_mode, settings.timeout_sec, settings.max_budget_usd) == ("api_key", 900, 0.5)
    assert ClaudeCodeSettings.from_config({"claude_auth_mode": "weird"}).auth_mode == "oauth_token"


# ---------------------------------------------------------------- JSON helpers & Cursor retry


def test_extract_json_handles_fences_and_prose():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": 2} Hope this helps') == {"a": 2}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_validate_against_message_schema():
    schema = message_schema("email")
    good = {"variants": [{"subject": "Hi", "body": "Hello", "personalization_note": "x", "low_personalization": False}]}
    assert validate(good, schema) == []
    bad = {"variants": [{"body": "Hello", "personalization_note": "x", "low_personalization": "no"}]}
    errors = validate(bad, schema)
    assert any("subject" in error for error in errors)
    assert any("low_personalization" in error for error in errors)


class _ScriptedCursor(CursorProvider):
    def __init__(self, replies):
        super().__init__("key")
        self.replies = list(replies)
        self.calls = 0

    def complete(self, system, user, model_id):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


_GOOD = json.dumps({"variants": [{"body": "Hi Ann", "personalization_note": "n", "low_personalization": False}]})


def test_cursor_retries_once_on_invalid_json():
    provider = _ScriptedCursor(["not json", _GOOD])
    result = provider.generate("p", GenerateOptions(json_schema=message_schema("linkedin_dm")))
    assert result.ok and provider.calls == 2 and result.attempts == 2
    assert result.structured["variants"][0]["body"] == "Hi Ann"


def test_cursor_fails_after_second_invalid_answer():
    provider = _ScriptedCursor(["{}", '{"variants": "nope"}'])
    result = provider.generate("p", GenerateOptions(json_schema=message_schema("linkedin_dm")))
    assert not result.ok and provider.calls == 2
    assert result.error_code == "invalid_json"


def test_cursor_provider_errors_are_not_retried():
    provider = _ScriptedCursor([AIProviderError("authentication_failed", "bad key")])
    result = provider.generate("p", GenerateOptions(json_schema=message_schema("email")))
    assert not result.ok and provider.calls == 1 and result.error_code == "authentication_failed"


# ---------------------------------------------------------------- prompt


class _Agency:
    name = "Acme Studio"
    website = "https://acme.example"
    country = "US"
    platforms = ["Webflow"]
    services = "Brand + Webflow"
    description = "Launched Northwind rebrand in May."
    fit_notes = "No developers"
    size_range = "2-10"
    partnership_interest: list = []
    partnership_notes = None


class _Contact:
    full_name = "Ann Lee"
    role = "CEO"


def test_prompt_contains_facts_rules_and_history():
    system, user = build_prompt(
        {"offer": {"company_name": "Pomvix", "sender_name": "Yuri"}},
        agency=_Agency(),
        contact=_Contact(),
        channel="email",
        step="follow_up_1",
        previous_messages=[{"channel": "email", "step": "initial", "body": "First email"}],
        variants=2,
    )
    assert "Northwind rebrand" in user
    assert "Ann Lee" in user and "CEO" in user
    assert "Pomvix" in user and "Yuri" in user
    assert "1 or 2 sentences" in user  # follow-up 1 rules
    assert "First email" in user
    assert "Write 2 distinct variant(s)" in user
    assert "{{" not in user
    assert "JSON" in system


def test_prompt_uses_channel_specific_rules_and_custom_template():
    _, note = build_prompt({}, agency=_Agency(), contact=_Contact(), channel="linkedin_note", step="initial", previous_messages=[], variants=1)
    assert "at most 200 characters" in note
    _, custom = build_prompt(
        {"prompt_template": "Agency={{agency}} Unknown={{nope}}", "channel_rules": {"linkedin_dm": "custom dm rule"}},
        agency=_Agency(), contact=None, channel="linkedin_dm", step="initial", previous_messages=[], variants=1,
    )
    assert custom.startswith("Agency={")
    assert "Unknown={{nope}}" in custom


# ---------------------------------------------------------------- post-generation checks


def test_linkedin_note_over_200_chars_blocks_approval():
    _, body, warnings = check_message(channel="linkedin_note", step="initial", subject="x", body="a" * 201)
    assert "note_too_long" in warnings and is_blocking(warnings)
    _, _, ok = check_message(channel="linkedin_note", step="initial", subject=None, body="a" * 200)
    assert ok == []


def test_note_subject_is_dropped_and_links_flagged():
    subject, _, warnings = check_message(channel="linkedin_note", step="initial", subject="Hi", body="see https://x.io")
    assert subject is None and "links_in_note" in warnings


def test_multiple_links_warn_without_blocking():
    _, _, warnings = check_message(channel="linkedin_dm", step="initial", subject=None, body="https://a.io and www.b.io")
    assert warnings == ["multiple_links"] and not is_blocking(warnings)
    assert count_links("one https://a.io/x?y=1.") == 1


def test_opt_out_line_is_added_once_to_initial_email():
    _, body, warnings = check_message(channel="email", step="initial", subject="Quick question", body="Hi Ann,\n\nShort pitch.")
    assert body.endswith(OPT_OUT_LINE) and "opt_out_added" in warnings
    _, again, warnings2 = check_message(channel="email", step="initial", subject="Quick question", body=body)
    assert again == body and "opt_out_added" not in warnings2
    curly = "Hi.\n\nIf this isn’t relevant, just reply “no” and I won’t follow up."
    _, kept, curly_warnings = check_message(channel="email", step="initial", subject="Quick question", body=curly)
    assert kept == "Hi.\n\n" + OPT_OUT_LINE and "opt_out_added" not in curly_warnings  # quotes straightened, not re-added
    _, follow, w3 = check_message(channel="email", step="follow_up_1", subject="Re", body="Nudge")
    assert OPT_OUT_LINE not in follow and "opt_out_added" not in w3


def test_email_without_subject_blocks():
    _, _, warnings = check_message(channel="email", step="follow_up_2", subject="  ", body="Body")
    assert "missing_subject" in warnings and is_blocking(warnings)


# ---------------------------------------------------------------- generation jobs


@pytest.fixture
def session_factory(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'gen.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)  # same expire_on_commit as production
    yield factory
    engine.dispose()


def _draft_from_humanize_prompt(prompt: str) -> dict:
    """The subject and body inside <draft>…</draft> of a Humanize prompt."""
    draft = prompt.split("<draft>\n", 1)[1].rsplit("\n</draft>", 1)[0]
    if draft.startswith("Subject: "):
        subject, body = draft.split("\n", 1)
        return {"subject": subject[len("Subject: "):], "body": body}
    return {"body": draft}


class FakeAgent:
    """Returns one message per variant; fails for agencies whose name contains 'Broken'."""

    def __init__(self):
        self.prompts: list[str] = []
        self.models: list[str | None] = []
        self.humanize_calls: list[tuple[str, GenerateOptions]] = []

    def generate(self, prompt: str, options: GenerateOptions) -> AgentResult:
        if options.append_system:  # the Humanize pass: return the draft unchanged, at no cost
            self.humanize_calls.append((prompt, options))
            return AgentResult(structured=_draft_from_humanize_prompt(prompt), cost_usd=0.0)
        self.prompts.append(prompt)
        self.models.append(options.model)
        if "Broken" in prompt:
            return AgentResult(error="Claude Code returned no structured output", error_code="no_structured_output")
        props = options.json_schema["properties"]["variants"]["items"]["properties"]
        channel_is_email = "subject" in props
        emphasis = props.get("offer_emphasis", {}).get("enum")
        count = int(re.search(r"Write (\d+) distinct", prompt).group(1))
        variants = []
        for index in range(count):
            item = {"body": f"Body {index + 1}", "personalization_note": "used launch", "low_personalization": index == 1}
            if channel_is_email:
                item["subject"] = "Quick question"
            if emphasis:
                item["offer_emphasis"] = emphasis[-1]
            variants.append(item)
        return AgentResult(structured={"variants": variants}, cost_usd=0.02)


def _agent(fake, model: str | None = "sonnet", kind: str = "claude_code") -> gen.ResolvedAgent:
    return gen.ResolvedAgent(provider=fake, kind=kind, model=model, timeout_sec=10, label="fake")


def _seed(factory):
    with factory() as s:
        ok = agencies.create_agency(s, AgencyCreate(
            name="Acme", website="acme.example", description="Launched a rebrand.",
            contacts=[ContactIn(full_name="Ann", email="ann@acme.example", linkedin_url="linkedin.com/in/ann"),
                      ContactIn(full_name="Bob", email="bob@acme.example")],
        ))
        broken = agencies.create_agency(s, AgencyCreate(name="Broken Co", website="broken.example", description="Has text",
                                                        contacts=[ContactIn(full_name="Cid", email="cid@broken.example")]))
        empty = agencies.create_agency(s, AgencyCreate(name="NoDesc", website="nodesc.example"))
        s.commit()
        return ok.id, broken.id, empty.id


def _job(factory, ids, **overrides):
    params = dict(channels=["email", "linkedin_note"], steps=["initial", "follow_up_1"], contacts="primary", variants=1)
    params.update(overrides)
    with factory() as s:
        job = PartnerGenerationJob(status="queued", provider="claude_code", params=gen.GenerationParams(**params).to_dict(), items=[])
        items = []
        for agency_id in ids:
            agency = s.get(PartnerAgency, agency_id)
            reason = gen._skip_reason(agency, gen.GenerationParams(**params))
            items.append({"agency_id": agency_id, "name": agency.name, "status": "skipped" if reason else "pending", "reason": reason, "errors": [], "created": 0})
        gen._recount(job, items)
        s.add(job)
        s.commit()
        return job.id


def test_batch_generates_drafts_and_isolates_failures(session_factory):
    ok_id, broken_id, empty_id = _seed(session_factory)
    job_id = _job(session_factory, [ok_id, broken_id, empty_id])
    fake = FakeAgent()
    job = gen.execute_job(job_id, session_factory, agent_override=_agent(fake))

    assert job.status == "completed"
    assert (job.total, job.skipped_count, job.failed_count) == (2, 1, 1)
    statuses = {item["name"]: item["status"] for item in job.items}
    assert statuses == {"Acme": "done", "Broken Co": "failed", "NoDesc": "skipped"}
    assert job.cost_usd == Decimal("0.0600")  # 3 successful calls for Acme; the failed call reports no cost

    with session_factory() as s:
        messages = s.scalars(select(OutreachMessage).where(OutreachMessage.agency_id == ok_id).order_by(OutreachMessage.id)).all()
        # primary contact only: email initial + email follow-up 1 + linkedin note initial (no note follow-ups)
        assert [(m.channel, m.sequence_step) for m in messages] == [
            ("email", "initial"), ("email", "follow_up_1"), ("linkedin_note", "initial")
        ]
        assert all(m.status == "draft" and m.agent_provider == "claude_code" for m in messages)
        assert all(m.agent_model == "sonnet" for m in messages)  # the configuration's model as fallback
        assert messages[0].body.endswith(OPT_OUT_LINE)  # added automatically
        assert messages[2].subject is None
    # The follow-up prompt saw the initial draft as history.
    follow_prompt = next(p for p in fake.prompts if "follow_up_1" in p and "Acme" in p)
    assert '"step": "initial"' in follow_prompt


def test_variants_and_all_contacts(session_factory):
    ok_id, _, _ = _seed(session_factory)
    job_id = _job(session_factory, [ok_id], channels=["email"], steps=["initial"], contacts="all", variants=2)
    gen.execute_job(job_id, session_factory, agent_override=_agent(FakeAgent()))
    with session_factory() as s:
        rows = s.scalars(select(OutreachMessage).order_by(OutreachMessage.id)).all()
        assert [(m.contact.full_name, m.variant_no, m.low_personalization) for m in rows] == [
            ("Ann", 1, False), ("Ann", 2, True), ("Bob", 1, False), ("Bob", 2, True)
        ]
        assert rows[0].generation_cost_usd == Decimal("0.0100")  # call cost split across variants


def test_unexpected_exception_for_one_agency_does_not_stop_batch(session_factory):
    ok_id, broken_id, _ = _seed(session_factory)

    class Exploding(FakeAgent):
        def generate(self, prompt, options):
            if "Broken" in prompt:
                raise RuntimeError("boom")
            return super().generate(prompt, options)

    job = gen.execute_job(_job(session_factory, [broken_id, ok_id]), session_factory, agent_override=_agent(Exploding()))
    statuses = {item["name"]: item["status"] for item in job.items}
    assert statuses == {"Broken Co": "failed", "Acme": "done"}
    assert "boom" in next(item for item in job.items if item["name"] == "Broken Co")["errors"][0]


def test_contact_without_email_and_no_general_email_skips_the_email_channel(session_factory):
    with session_factory() as s:
        agency = agencies.create_agency(s, AgencyCreate(name="Li", website="li.example", description="x",
                                                       contacts=[ContactIn(full_name="Dee", linkedin_url="linkedin.com/in/dee")]))
        s.commit()
        agency_id = agency.id
    job = gen.execute_job(_job(session_factory, [agency_id], channels=["email"], steps=["initial"]), session_factory,
                          agent_override=_agent(FakeAgent()))
    item = job.items[0]
    assert item["status"] == "skipped" and "no contact email or general email" in item["reason"]


def test_contact_without_email_gets_the_email_at_the_general_address(session_factory):
    with session_factory() as s:
        agency = agencies.create_agency(s, AgencyCreate(name="Gi", website="gi.example", description="x",
                                                       general_email="hello@gi.example",
                                                       contacts=[ContactIn(full_name="Julien Kreuk", role="Founder")]))
        s.commit()
        agency_id = agency.id
    fake = FakeAgent()
    job = gen.execute_job(_job(session_factory, [agency_id], channels=["email"], steps=["initial"]), session_factory,
                          agent_override=_agent(fake))
    assert job.items[0]["status"] == "done"
    assert '"name": "Julien Kreuk"' in fake.prompts[0]
    assert "general inbox" in fake.prompts[0] and "greet this person by first name" in fake.prompts[0]
    with session_factory() as s:
        message = s.scalar(select(OutreachMessage))
        assert message.contact is not None and message.contact.full_name == "Julien Kreuk"
        out = agencies.message_out(message, {message.contact.id: message.contact.full_name})
        assert (out.recipient_email, out.recipient_is_general) == ("hello@gi.example", True)


def test_agency_without_contacts_is_greeted_hi_there(session_factory):
    with session_factory() as s:
        agency = agencies.create_agency(s, AgencyCreate(name="Ni", website="ni.example", description="x",
                                                       general_email="hello@ni.example"))
        s.commit()
        agency_id = agency.id
    fake = FakeAgent()
    gen.execute_job(_job(session_factory, [agency_id], channels=["email"], steps=["initial"]), session_factory,
                    agent_override=_agent(fake))
    assert 'greet with \\"Hi there\\"' in fake.prompts[0]


def test_email_recipient_prefers_the_contact_address(db_session):
    agency = agencies.create_agency(db_session, AgencyCreate(
        name="R", website="r.example", general_email="info@r.example",
        contacts=[ContactIn(full_name="Ann", email="ann@r.example"), ContactIn(full_name="Bob")],
    ))
    ann, bob = sorted(agency.contacts, key=lambda c: c.full_name)
    assert agencies.email_recipient(agency, ann) == ("ann@r.example", False)
    assert agencies.email_recipient(agency, bob) == ("info@r.example", True)
    assert agencies.email_recipient(agency, None) == ("info@r.example", True)
    agency.general_email = None
    assert agencies.email_recipient(agency, bob) == (None, False)


def test_regenerate_replaces_the_same_message(session_factory):
    ok_id, _, _ = _seed(session_factory)
    gen.execute_job(_job(session_factory, [ok_id], channels=["linkedin_dm"], steps=["initial"]), session_factory, agent_override=_agent(FakeAgent()))
    with session_factory() as s:
        message = s.scalar(select(OutreachMessage))
        message.body = "old text"
        message.status = "approved"
        s.commit()
        message_id = message.id
        job = PartnerGenerationJob(
            status="queued", provider="claude_code",
            params=gen.GenerationParams(channels=["linkedin_dm"], steps=["initial"], skip_without_description=False, regenerate_message_id=message_id).to_dict(),
            items=[{"agency_id": ok_id, "name": "Acme", "status": "pending", "reason": None, "errors": [], "created": 0}],
        )
        gen._recount(job, job.items)
        s.add(job)
        s.commit()
        job_id = job.id
    gen.execute_job(job_id, session_factory, agent_override=_agent(FakeAgent()))
    with session_factory() as s:
        rows = s.scalars(select(OutreachMessage)).all()
        assert len(rows) == 1
        assert rows[0].id == message_id and rows[0].body == "Body 1" and rows[0].status == "draft"


def test_job_without_configured_provider_fails_cleanly(session_factory):
    ok_id, _, _ = _seed(session_factory)
    job = gen.execute_job(_job(session_factory, [ok_id]), session_factory)
    assert job.status == "failed"
    assert "Settings" in job.error


# ---------------------------------------------------------------- drafts


def _draft(session, agency_id, **fields):
    data = dict(agency_id=agency_id, channel="email", sequence_step="initial", subject="Hi there", body="Body", status="draft", warnings=[])
    data.update(fields)
    message = OutreachMessage(**data)
    session.add(message)
    session.flush()
    return message


def test_approve_rules(db_session):
    agency = agencies.create_agency(db_session, AgencyCreate(name="A", website="a.example"))
    good = _draft(db_session, agency.id)
    blocked = _draft(db_session, agency.id, channel="linkedin_note", subject=None, warnings=["note_too_long"])
    sent = _draft(db_session, agency.id, status="sent")
    gen.approve(db_session, good)
    assert good.status == "approved"
    with pytest.raises(HTTPException):
        gen.approve(db_session, blocked)
    with pytest.raises(HTTPException):
        gen.approve(db_session, sent)
    result = gen.bulk_approve(db_session, [blocked.id, sent.id, good.id])
    assert result == {"approved": 0, "blocked": [blocked.id], "skipped": 1}


def test_editing_rechecks_and_requires_new_approval(db_session):
    agency = agencies.create_agency(db_session, AgencyCreate(name="A", website="a.example"))
    note = _draft(db_session, agency.id, channel="linkedin_note", subject=None, body="x" * 250, warnings=["note_too_long"])
    gen.edit_message(db_session, note, None, "Short note")
    assert note.warnings == []
    gen.approve(db_session, note)
    gen.edit_message(db_session, note, None, "Changed")
    assert note.status == "draft"


def test_sent_messages_cannot_be_deleted_or_edited(db_session):
    agency = agencies.create_agency(db_session, AgencyCreate(name="A", website="a.example"))
    sent = _draft(db_session, agency.id, status="sent")
    draft = _draft(db_session, agency.id)
    assert gen.delete_messages(db_session, [sent.id, draft.id]) == 1
    with pytest.raises(HTTPException):
        gen.edit_message(db_session, sent, None, "new")


def test_preview_counts(db_session):
    a = agencies.create_agency(db_session, AgencyCreate(name="A", website="a.example", description="d"))
    b = agencies.create_agency(db_session, AgencyCreate(name="B", website="b.example"))
    c = agencies.create_agency(db_session, AgencyCreate(name="C", website="c.example", description="d", stage="do_not_contact"))
    assert gen.preview(db_session, [a.id, b.id, c.id], True) == {
        "total": 3, "without_description": 1, "blocked_stage": 1, "to_process": 1,
        "emails_to_contact": 0, "emails_to_general": 0, "emails_without_address": 1,
    }
    assert gen.preview(db_session, [a.id, b.id, c.id], False)["to_process"] == 2


def test_preview_counts_emails_to_the_general_address(db_session):
    personal = agencies.create_agency(db_session, AgencyCreate(
        name="P", website="p.example", description="d", contacts=[ContactIn(full_name="Ann", email="ann@p.example")]))
    named = agencies.create_agency(db_session, AgencyCreate(
        name="N", website="n.example", description="d", general_email="hi@n.example", contacts=[ContactIn(full_name="Bo")]))
    team = agencies.create_agency(db_session, AgencyCreate(name="T", website="t.example", description="d", general_email="hi@t.example"))
    nothing = agencies.create_agency(db_session, AgencyCreate(name="X", website="x.example", description="d", contacts=[ContactIn(full_name="Cy")]))
    result = gen.preview(db_session, [personal.id, named.id, team.id, nothing.id], True)
    assert result["to_process"] == 4
    assert (result["emails_to_contact"], result["emails_to_general"], result["emails_without_address"]) == (1, 2, 1)


@pytest.mark.asyncio
async def test_settings_api_roundtrip(async_client):
    response = await async_client.get("/api/v1/partner-agencies/settings")
    body = response.json()
    assert body["default_provider"] == "cursor"
    assert "{{agency}}" in body["prompt_template"]
    updated = await async_client.put(
        "/api/v1/partner-agencies/settings",
        json={"default_provider": "claude_code", "offer": {"company_name": "Pomvix", "sender_name": "Yuri"},
              "channel_rules": {"linkedin_dm": "Custom DM rule"}},
    )
    data = updated.json()
    assert data["default_provider"] == "claude_code"
    assert data["offer"]["sender_name"] == "Yuri"
    assert data["channel_rules"]["linkedin_dm"] == "Custom DM rule"
    assert "60 to 90 words" in data["channel_rules"]["email_initial"]
    bad = await async_client.put("/api/v1/partner-agencies/settings", json={"channel_rules": {"fax": "x"}})
    assert bad.status_code == 422


@pytest.mark.asyncio
async def test_drafts_api_bulk_routes_are_not_shadowed(async_client):
    created = await async_client.post("/api/v1/partner-agencies", json={"name": "A", "website": "a.example"})
    agency_id = created.json()["id"]
    from app.database import get_db
    from app.main import app

    async for session in app.dependency_overrides[get_db]():
        session.add(OutreachMessage(agency_id=agency_id, channel="linkedin_dm", sequence_step="initial", body="Hi", status="draft", warnings=[]))
        session.add(OutreachMessage(agency_id=agency_id, channel="linkedin_note", sequence_step="initial", body="x" * 300, status="draft", warnings=["note_too_long"]))
        await session.commit()
    listing = (await async_client.get("/api/v1/partner-agencies/messages")).json()
    ids = [item["id"] for item in listing["items"]]
    assert listing["total"] == 2 and [item["blocking"] for item in listing["items"]] == [True, False]  # note, then dm by channel order
    approved = await async_client.post("/api/v1/partner-agencies/messages/bulk/approve", json={"ids": ids})
    assert approved.status_code == 200, approved.text
    assert approved.json()["approved"] == 1 and len(approved.json()["blocked"]) == 1
    deleted = await async_client.post("/api/v1/partner-agencies/messages/bulk/delete", json={"ids": ids})
    assert deleted.json() == {"deleted": 2}


def test_leads_outreach_can_use_claude_code_as_active_agent(db_session, monkeypatch):
    """LinkedIn Outreach (CRM leads) goes through complete_with_active_provider; Claude Code must work there."""
    from app.ai.providers.claude_code_provider import ClaudeCodeProvider
    from app.discovery.ai_query_planner import complete_with_active_provider
    from app.models.ai import AIProviderConfiguration, AIProviderSetting

    seen = {}

    def fake_generate(self, prompt, options):
        seen.update(prompt=prompt, system=options.system, model=options.model, schema=options.json_schema, mode=self.settings.auth_mode)
        return AgentResult(text="  Hi Ann, saw your post.  ", cost_usd=0.01)

    monkeypatch.setattr(ClaudeCodeProvider, "generate", fake_generate)
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    row = AIProviderConfiguration(
        name="Claude", provider_type="claude_code", enabled=True,
        config_json=json.dumps({"model_id": "sonnet", "claude_auth_mode": "oauth_token"}),
    )
    db_session.add(row)
    db_session.flush()
    db_session.add(AIProviderSetting(active_configuration_id=row.id))
    db_session.flush()
    text = complete_with_active_provider(db_session, "Write one message", '{"person": "Ann"}')
    assert text == "Hi Ann, saw your post."
    assert seen == {"prompt": '{"person": "Ann"}', "system": "Write one message", "model": "sonnet", "schema": None, "mode": "oauth_token"}


# ---------------------------------------------------------------- model choice


def test_claude_model_whitelist():
    for alias in ("haiku", "sonnet", "opus", " Opus "):
        assert claude_model(alias) == alias.strip().lower()
    for bad in ("fable", "claude-opus-4-1", "opus --dangerously-skip-permissions", "--bare", "sonnet;id"):
        with pytest.raises(AIProviderError) as exc:
            claude_model(bad)
        assert exc.value.error_type == "invalid_model"
    for empty in (None, "", "  "):
        with pytest.raises(AIProviderError) as exc:
            claude_model(empty)
        assert exc.value.error_type == "model_required"


def test_claude_request_always_carries_a_whitelisted_model():
    provider = ClaudeCodeProvider("", {"claude_auth_mode": "oauth_token"})
    body = provider.build_request("hi", GenerateOptions(system="s", model="Haiku"))
    assert body["model"] == "haiku"
    for bad in (None, "", "fable", "opus --bare"):
        with pytest.raises(AIProviderError):
            provider.build_request("hi", GenerateOptions(model=bad))


def test_claude_does_not_call_the_worker_without_a_valid_model(monkeypatch):
    import httpx

    def no_network(*args, **kwargs):
        raise AssertionError("the worker must not be called")

    monkeypatch.setattr(httpx, "Client", no_network)
    provider = ClaudeCodeProvider("", {})
    missing = provider.generate("hi", GenerateOptions(model=None))
    assert not missing.ok and missing.error_code == "model_required"
    unlisted = provider.generate("hi", GenerateOptions(model="claude-3-opus"))
    assert not unlisted.ok and unlisted.error_code == "invalid_model"
    mock = MockClaudeCodeProvider("", {}).generate("hi", GenerateOptions(model="fable"))
    assert mock.error_code == "invalid_model"
    assert provider.validate_model_id("fable")[0] is False
    assert provider.validate_model_id("opus") == (True, None)


def test_model_for_order_and_slots():
    config = {"default_models": {"claude_code": {"email_initial": "haiku", "email_follow_up": "opus"}, "cursor": {"linkedin_dm": "gpt-5"}}}
    pick = lambda kind, channel, step, override=None, fallback=None: gen.model_for(  # noqa: E731
        kind, channel, step, override=override, config=config, fallback=fallback
    )
    assert pick("claude_code", "email", "initial", fallback="sonnet") == "haiku"
    assert pick("claude_code", "email", "follow_up_2", fallback="sonnet") == "opus"  # follow-ups share one slot
    assert pick("claude_code", "linkedin_dm", "initial", fallback="sonnet") == "sonnet"  # config model as fallback
    assert pick("claude_code", "email", "initial", override="sonnet") == "sonnet"  # dialog choice wins
    assert pick("cursor", "linkedin_dm", "follow_up_1") == "gpt-5"
    assert pick("cursor", "email", "initial") is None  # Cursor may use its own default
    with pytest.raises(AIProviderError) as exc:
        pick("claude_code", "linkedin_note", "initial")
    assert exc.value.error_type == "model_required"
    with pytest.raises(AIProviderError):
        pick("claude_code", "email", "initial", override="fable")
    with pytest.raises(AIProviderError):
        pick("cursor", "email", "initial", override="gpt-5 --rm")


def test_job_uses_per_slot_defaults_and_stores_the_model(session_factory):
    ok_id, _, _ = _seed(session_factory)
    with session_factory() as s:
        agencies.update_config(s, {"default_models": {"claude_code": {"email_initial": "haiku", "linkedin_note": "opus"}}})
        s.commit()
    fake = FakeAgent()
    gen.execute_job(_job(session_factory, [ok_id]), session_factory, agent_override=_agent(fake, model="sonnet"))
    with session_factory() as s:
        rows = s.scalars(select(OutreachMessage).order_by(OutreachMessage.id)).all()
        assert [(m.channel, m.sequence_step, m.agent_model) for m in rows] == [
            ("email", "initial", "haiku"), ("email", "follow_up_1", "sonnet"), ("linkedin_note", "initial", "opus")
        ]
    assert fake.models == ["haiku", "sonnet", "opus"]


def test_job_model_override_applies_to_every_message(session_factory):
    ok_id, _, _ = _seed(session_factory)
    fake = FakeAgent()
    gen.execute_job(_job(session_factory, [ok_id], model="opus"), session_factory, agent_override=_agent(fake, model="haiku"))
    assert set(fake.models) == {"opus"}


def test_claude_without_any_model_never_calls_the_agent(session_factory):
    ok_id, _, _ = _seed(session_factory)
    fake = FakeAgent()
    job = gen.execute_job(_job(session_factory, [ok_id]), session_factory, agent_override=_agent(fake, model=None))
    assert job.status == "failed" and fake.prompts == []
    assert "Choose a Claude Code model" in job.items[0]["errors"][0]


def _claude_config(session, model: str | None):
    from app.models.ai import AIProviderConfiguration

    session.add(AIProviderConfiguration(
        name="Claude", provider_type="claude_code", enabled=True,
        config_json=json.dumps({"model_id": model, "claude_auth_mode": "oauth_token"}),
    ))
    session.flush()


def test_create_job_rejects_missing_or_unlisted_claude_model(db_session, monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    _claude_config(db_session, None)
    agency = agencies.create_agency(db_session, AgencyCreate(name="A", website="a.example", description="d"))
    params = lambda **kw: gen.GenerationParams(channels=["email"], steps=["initial"], **kw)  # noqa: E731
    with pytest.raises(HTTPException) as exc:
        gen.create_job(db_session, [agency.id], params(), "claude_code")
    assert exc.value.status_code == 422 and "Choose a Claude Code model" in exc.value.detail
    with pytest.raises(HTTPException) as exc:
        gen.create_job(db_session, [agency.id], params(model="fable"), "claude_code")
    assert exc.value.status_code == 422 and "fable" in exc.value.detail
    job = gen.create_job(db_session, [agency.id], params(model="Haiku"), "claude_code")
    assert job.params["model"] == "haiku"


def test_regenerate_keeps_the_previous_model_unless_another_is_chosen(db_session, monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    _claude_config(db_session, "sonnet")
    agency = agencies.create_agency(db_session, AgencyCreate(name="A", website="a.example", description="d"))
    message = _draft(db_session, agency.id, agent_provider="claude_code", agent_model="opus")
    assert gen.create_regenerate_job(db_session, message.id, None).params["model"] == "opus"
    assert gen.create_regenerate_job(db_session, message.id, None, "haiku").params["model"] == "haiku"


@pytest.mark.asyncio
async def test_settings_api_default_models(async_client):
    saved = await async_client.put(
        "/api/v1/partner-agencies/settings",
        json={"default_models": {"claude_code": {"email_initial": "Haiku", "linkedin_dm": ""}, "cursor": {"email_follow_up": "gpt-5"}}},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["default_models"] == {"claude_code": {"email_initial": "haiku"}, "cursor": {"email_follow_up": "gpt-5"}}
    bad = await async_client.put("/api/v1/partner-agencies/settings", json={"default_models": {"claude_code": {"email_initial": "fable"}}})
    assert bad.status_code == 422
    bad_slot = await async_client.put("/api/v1/partner-agencies/settings", json={"default_models": {"claude_code": {"fax": "haiku"}}})
    assert bad_slot.status_code == 422


@pytest.mark.asyncio
async def test_models_endpoint_lists_claude_aliases(async_client):
    response = await async_client.get("/api/v1/partner-agencies/models")
    assert response.status_code == 200, response.text
    claude = next(item for item in response.json() if item["provider"] == "claude_code")
    assert [m["id"] for m in claude["models"]] == ["haiku", "sonnet", "opus"]
    assert claude["configured"] is False


# ---------------------------------------------------------------- partnership models

from app.services import partner_offers as offers  # noqa: E402


def _prompt(config=None, *, channel="email", step="initial", agency=None, **kw):
    return build_prompt(
        config or {}, agency=agency or _Agency(), contact=_Contact(), channel=channel, step=step,
        previous_messages=[], variants=1, **kw,
    )[1]


def test_auto_without_interest_lets_the_agent_choose_the_lead():
    user = _prompt(offer_mode="auto")
    assert "White-label (key: white_label)" in user and "Referral (key: referral)" in user
    assert "design or branding studio" in user and "personalization_note" in user
    assert "Would either of these be useful for you?" in user
    assert "never invent percentages" in user
    assert "{{" not in user


def test_auto_with_interest_leads_with_it():
    agency = _Agency()
    agency.partnership_interest = ["referral"]
    user = _prompt(offer_mode="auto", agency=agency)
    assert "interested in: Referral. Lead with Referral." in user
    assert "design or branding studio" not in user
    assert offers.forced_lead({}, "auto", agency) == "referral"


def test_all_mode_and_specific_format():
    user = _prompt(offer_mode="all")
    assert "as equals, in the order listed" in user
    assert user.index("White-label (key") < user.index("Referral (key")
    only = _prompt(offer_mode="white_label")
    assert "Present only the White-label format." in only
    assert "Referral (key" not in only and "payout" not in only.lower()
    assert offers.emphasis_keys({}, "white_label", "email") == ["white_label"]


def test_referral_terms_come_from_settings():
    models = offers.default_models()
    models[1]["params"] = {"percent": 15, "months": 6, "payout_days": 30}
    user = _prompt({"partnership_models": models}, offer_mode="referral")
    assert "Commission: 15% of the invoices" in user
    assert "paid for 6 months" in user and "within 30 days" in user
    assert "10%" not in user
    assert "introduce the client and get 15% of what they pay us" not in user  # single format: no two-format example
    both = _prompt({"partnership_models": models}, offer_mode="all")
    assert "get 15% of what they pay us" in both and "10%" not in both


def test_disabled_format_is_left_out_and_cannot_be_chosen():
    models = offers.default_models()
    models[1]["enabled"] = False
    config = {"partnership_models": models}
    user = _prompt(config, offer_mode="auto")
    assert "(key: referral)" not in user and "Commission:" not in user  # the format is not offered
    assert "referral" not in offers.partnership_block(config, mode="auto", agency=_Agency(), channel="email", step="initial").lower()
    assert offers.emphasis_keys(config, "auto", "email") == ["white_label"]
    with pytest.raises(ValueError):
        offers.check_offer_mode(config, "referral")


def test_channel_specific_partnership_instructions():
    note = _prompt(channel="linkedin_note", offer_mode="all")
    assert "Do not mention partnership formats" in note and "Commission" not in note
    assert offers.emphasis_keys({}, "all", "linkedin_note") == []
    dm = _prompt(channel="linkedin_dm")
    assert "ways of working together are flexible" in dm
    follow_1 = _prompt(step="follow_up_1")
    assert "Do not re-pitch the formats" in follow_1
    follow_2 = _prompt(step="follow_up_2", previous_lead="white_label")
    assert "emphasis on Referral, the format that came second" in follow_2


def test_message_schema_asks_for_offer_emphasis():
    from app.ai.structured import validate

    schema = message_schema("email", ["white_label", "referral"])
    item = schema["properties"]["variants"]["items"]
    assert item["properties"]["offer_emphasis"]["enum"] == ["white_label", "referral"]
    assert "offer_emphasis" in item["required"]
    good = {"variants": [{"subject": "Hi", "body": "b", "personalization_note": "n", "low_personalization": False, "offer_emphasis": "referral"}]}
    assert validate(good, schema) == []
    good["variants"][0]["offer_emphasis"] = "equity"
    assert validate(good, schema)
    assert "offer_emphasis" not in message_schema("linkedin_note")["properties"]["variants"]["items"]["properties"]


def test_validate_partnership_models():
    cleaned = offers.validate_models(offers.default_models())
    assert [item["order"] for item in cleaned] == [1, 2]
    bad_cases = [
        [{"key": "x y", "name": "N", "description": "d"}],
        [{"key": "unknown", "name": "N", "description": "d"}],
        [{"key": "aa", "name": "N", "description": "d"}, {"key": "aa", "name": "M", "description": "d"}],
        [{"key": "rev", "name": "N", "description": "d", "terms": "{{share}}% of revenue"}],
        [{"key": "rev", "name": "N", "description": "d", "params": {"share": "lots"}}],
    ]
    for models in bad_cases:
        with pytest.raises(ValueError):
            offers.validate_models(models)
    custom = offers.validate_models([{"key": "rev_share", "name": "Rev share", "description": "d", "terms": "{{share}}%", "params": {"share": 7.5}}])
    assert offers.render_terms(custom[0]) == "7.5%"


def test_generation_saves_offer_emphasis_and_agent_model(session_factory):
    ok_id, _, _ = _seed(session_factory)
    fake = FakeAgent()
    job_id = _job(session_factory, [ok_id], channels=["email", "linkedin_note"], steps=["initial"], offer="all")
    gen.execute_job(job_id, session_factory, agent_override=_agent(fake, model="haiku"))
    with session_factory() as s:
        rows = s.scalars(select(OutreachMessage).order_by(OutreachMessage.id)).all()
        assert [(m.channel, m.offer_emphasis, m.agent_model) for m in rows] == [
            ("email", "referral", "haiku"),  # the agent's choice among the allowed keys
            ("linkedin_note", None, "haiku"),  # notes never name a format
        ]
    assert "as equals" in fake.prompts[0]


def test_unlisted_emphasis_from_the_agent_falls_back_to_the_planned_lead():
    assert gen._emphasis({"offer_emphasis": "equity"}, ["white_label", "referral"], "white_label") == "white_label"
    assert gen._emphasis({}, ["white_label"], "white_label") == "white_label"
    assert gen._emphasis({"offer_emphasis": "referral"}, [], None) is None


def test_create_job_rejects_unknown_offer(db_session, monkeypatch):
    monkeypatch.delenv("POMLEAD_MOCK_PROVIDERS", raising=False)
    _claude_config(db_session, "haiku")
    agency = agencies.create_agency(db_session, AgencyCreate(name="A", website="a.example", description="d"))
    params = gen.GenerationParams(channels=["email"], steps=["initial"], offer="equity")
    with pytest.raises(HTTPException) as exc:
        gen.create_job(db_session, [agency.id], params, "claude_code")
    assert exc.value.status_code == 422
    job = gen.create_job(db_session, [agency.id], gen.GenerationParams(channels=["email"], steps=["initial"], offer="referral"), "claude_code")
    assert job.params["offer"] == "referral"


@pytest.mark.asyncio
async def test_settings_api_partnership_models(async_client):
    body = (await async_client.get("/api/v1/partner-agencies/settings")).json()
    assert [item["key"] for item in body["partnership_models"]] == ["white_label", "referral"]
    models = body["partnership_models"]
    models[1]["params"]["percent"] = 12
    models.append({"key": "rev_share", "name": "Revenue share", "description": "Shared revenue", "terms": "", "params": {}, "enabled": False})
    saved = await async_client.put("/api/v1/partner-agencies/settings", json={"partnership_models": [models[1], models[0], models[2]]})
    assert saved.status_code == 200, saved.text
    data = saved.json()["partnership_models"]
    assert [(item["key"], item["order"]) for item in data] == [("referral", 1), ("white_label", 2), ("rev_share", 3)]
    assert data[0]["params"]["percent"] == 12
    meta = (await async_client.get("/api/v1/partner-agencies/meta")).json()
    assert [item["key"] for item in meta["partnership_models"]] == ["referral", "white_label", "rev_share"]
    bad = await async_client.put("/api/v1/partner-agencies/settings", json={"partnership_models": [{"key": "all", "name": "x", "description": "y"}]})
    assert bad.status_code == 422


# ---------------------------------------------------------------- how we describe ourselves


def test_prompt_introduces_us_as_a_web_development_studio():
    user = _prompt()
    assert 'only as "a web development studio"' in user and "never mention our size" in user


def test_self_description_warning():
    for text in ("We're a small team of developers.", "I'm a solo developer", "Our team builds sites",
                 "We are a one-person studio", "Pomvix is a web development team"):
        assert "self_description" in check_message(channel="linkedin_dm", step="initial", subject=None, body=text)[2], text
    for text in ("We're a web development studio.", "Happy to help your team with builds."):
        assert "self_description" not in check_message(channel="linkedin_dm", step="initial", subject=None, body=text)[2], text
    assert not is_blocking(["self_description"])


def test_initial_email_rules_ask_for_an_observation_not_a_retold_project():
    from app.services.partner_prompt import DEFAULT_CHANNEL_RULES, DEFAULT_GENERAL_RULES

    rules = DEFAULT_CHANNEL_RULES["email_initial"]
    assert "genuine reaction to one concrete detail" in rules
    assert "Never retell the agency its own project, brief or positioning" in rules and "never quote their texts" in rules
    assert "no detail you could honestly react to" in rules and "low_personalization to true" in rules
    assert "fits every format you mentioned" in rules
    assert '"Hi there,"' in DEFAULT_GENERAL_RULES and '"Hi <first name>," (with a comma)' in DEFAULT_GENERAL_RULES

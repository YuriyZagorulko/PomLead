"""Text rules, typography fixes, the Humanize pass and how drafts keep both versions."""

from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.ai.providers.base import AgentResult, GenerateOptions
from app.ai.providers.claude_code_provider import ClaudeCodeProvider
from app.ai.providers.cursor_provider import CursorProvider
from app.database import Base
from app.models.partner_agencies import OutreachMessage, PartnerGenerationJob, PartnerSettings
from app.schemas.partner_agencies import AgencyCreate, ContactIn
from app.services import partner_agencies as agencies
from app.services import partner_generation as gen
from app.services import partner_humanize as hz
from app.services.partner_prompt import OPT_OUT_LINE, build_prompt, check_message
from app.services.partner_text import (
    DEFAULT_BANNED_PHRASES,
    apply_signature,
    clean_phrases,
    fix_typography,
    text_violations,
)

# ---------------------------------------------------------------- characters and phrases


def test_dashes_are_violations_but_hyphens_are_not():
    assert "dashes" in text_violations("We build sites — fast.", [])
    assert "dashes" in text_violations("Pages 2–5 work.", [])
    assert text_violations("A follow-up on white-label work, built in-house.", []) == []


def test_banned_phrases_match_word_forms_and_ignore_case_and_curly_apostrophes():
    found = text_violations(
        "Leveraging our robust stack. I hope you’re doing well. We unlocked synergies.", DEFAULT_BANNED_PHRASES
    )
    assert {"banned_phrase:leverage", "banned_phrase:robust", "banned_phrase:I hope you're doing well",
            "banned_phrase:unlock", "banned_phrase:synergy"} <= set(found)
    assert text_violations("Clean copy about a launch.", DEFAULT_BANNED_PHRASES) == []
    # "excited to" is a phrase, so "excited" alone is fine.
    assert text_violations("They were excited.", ["excited to"]) == []


def test_formal_sign_offs_emoji_and_markdown_are_violations():
    assert "sign_off" in text_violations("Short note.\n\nBest regards,", [])
    assert "sign_off" in text_violations("Short note.\n\nCheers!", [])
    assert "sign_off" in text_violations("Thanks in advance for a look.", [])
    assert "emoji" in text_violations("Nice launch 🚀", [])
    assert "markdown" in text_violations("We do **white-label** work.", [])
    assert "markdown" in text_violations("Formats:\n- white-label\n- referral", [])
    assert text_violations("Hi Ann,\n\nThanks for the reply about the launch.", []) == []


def test_typography_is_fixed_automatically():
    text = "“Quoted” and ‘single’ «guillemets» it’s… a b c"
    assert fix_typography(text) == "\"Quoted\" and 'single' \"guillemets\" it's... a b c"


def test_check_message_fixes_typography_and_reports_rules_without_blocking():
    subject, body, warnings = check_message(
        channel="email", step="follow_up_1", subject="Quick “idea”", body="Short — nudge…\n\nKind regards", phrases=["nudge"]
    )
    assert subject == 'Quick "idea"' and "…" not in body and "..." in body
    assert {"dashes", "sign_off", "banned_phrase:nudge"} <= set(warnings)
    from app.services.partner_prompt import is_blocking

    assert not is_blocking(warnings)


def test_signature_goes_before_the_opt_out_line_on_its_own_line():
    body = f"Hi Ann,\n\nShort pitch?\n\n{OPT_OUT_LINE}"
    signed = apply_signature(body, "Yuri", OPT_OUT_LINE)
    assert signed == f"Hi Ann,\n\nShort pitch?\n\nYuri\n\n{OPT_OUT_LINE}"
    assert apply_signature(signed, "Yuri", OPT_OUT_LINE) == signed  # not added twice
    assert apply_signature("Nudge.", "Yuri", None) == "Nudge.\n\nYuri"
    assert apply_signature("Nudge.", "", None) == "Nudge."
    _, note, _ = check_message(channel="linkedin_note", step="initial", subject=None, body="Hi Ann", signature="Yuri")
    assert note == "Hi Ann,"  # greeting normalized; signature only in emails


def test_clean_phrases_trims_and_dedupes():
    assert clean_phrases(["  leverage ", "Leverage", "I hope you’re  well", ""]) == ["leverage", "I hope you're well"]


def test_generation_prompt_carries_the_hard_rules_and_custom_banned_list():
    system, user = build_prompt(
        {"banned_phrases": ["circle back"]},
        agency=type("A", (), {"name": "N", "website": "n.io", "country": None, "size_range": None, "platforms": [],
                              "services": None, "description": "d", "fit_notes": None, "partnership_interest": [],
                              "partnership_notes": None})(),
        contact=None, channel="email", step="initial", previous_messages=[], variants=1,
        feedback="the banned phrase \"circle back\"",
    )
    assert "No long or medium dashes" in system and '"circle back"' in system and "leverage" not in system
    assert "Best regards" in system
    assert "broke these rules" in user and "circle back" in user


# ---------------------------------------------------------------- the Humanize call for both providers


def test_claude_code_humanize_request_appends_the_skill_and_uses_sonnet():
    system, user, skill = hz.build_request(
        {}, channel="email", step="initial", subject="Quick idea", body="Hi Ann,\n\nPitch.", opt_out_line=OPT_OUT_LINE
    )
    assert skill.startswith("---\nname: humanizer") and "Humanizer" in skill
    model = hz.humanize_model({}, "claude_code", "sonnet")
    assert model == "sonnet"
    body = ClaudeCodeProvider().build_request(user, hz.options(system, skill, model, "email", 60))
    assert body["model"] == "sonnet"
    assert body["append_system_prompt"] == skill  # the worker writes it to a file for --append-system-prompt-file
    assert body["system"] == system and skill not in body["system"]
    assert body["json_schema"]["required"] == ["subject", "body"]
    assert "<draft>\nSubject: Quick idea\nHi Ann,\n\nPitch.\n</draft>" in user
    assert OPT_OUT_LINE in user and "60 to 90 words" in user and "125" in user


def test_cursor_humanize_puts_the_skill_into_the_prompt():
    sent = {}

    class Capture(CursorProvider):
        def complete(self, system, user, model_id):
            sent.update(system=system, user=user, model=model_id)
            return '{"body": "Hi Ann, short note."}'

    system, user, skill = hz.build_request({}, channel="linkedin_dm", step="initial", subject=None, body="Hi Ann", opt_out_line=None)
    model = hz.humanize_model({}, "cursor", "gpt-5")
    assert model == "gpt-5"  # empty Cursor setting: the generation model
    result = Capture("key").generate(user, hz.options(system, skill, model, "linkedin_dm", 60))
    assert result.ok and result.structured == {"body": "Hi Ann, short note."}
    assert sent["system"].startswith(system) and skill.strip() in sent["system"]
    assert sent["model"] == "gpt-5"
    assert hz.humanize_model({"humanize_models": {"cursor": "fast-model"}}, "cursor", "gpt-5") == "fast-model"


def test_guard_keeps_links_numbers_and_limits():
    ok = dict(channel="email", step="follow_up_1", opt_out_line=None)
    assert hz.guard(original="See https://a.io, 10% for 12 months.", rewritten="10% for 12 months, see https://a.io.", **ok) is None
    assert hz.guard(original="See https://a.io", rewritten="See https://b.io", **ok) == "the link changed"
    assert hz.guard(original="10% for 12 months", rewritten="10% for a year", **ok) == "numbers changed"
    assert hz.guard(channel="linkedin_note", step="initial", opt_out_line=None, original="x" * 150, rewritten="x" * 201)
    words = " ".join(["word"] * 60)
    assert hz.guard(channel="email", step="initial", opt_out_line=OPT_OUT_LINE, original=words, rewritten="word " * 10)


# ---------------------------------------------------------------- jobs: both versions stored, one retry on rule violations


@pytest.fixture
def factory(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'h.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)
    engine.dispose()


PITCH = (
    "Hi Ann,\n\nYour Northwind site makes the product photos do the selling, and the checkout stays out of the way. "
    "We are a web development studio. We can build under your brand from your Figma to launch, or you introduce the "
    "client and get 10% of what they pay us. Would either of these be useful for your projects?\n\n" + OPT_OUT_LINE
)


class ScriptedAgent:
    """Generation answers come from `drafts` in order; the Humanize pass applies `rewrite`."""

    def __init__(self, drafts, rewrite=lambda body: body.replace("makes the product photos do the selling", "lets the photos sell"),
                 humanize_error=None):
        self.drafts = list(drafts)
        self.rewrite = rewrite
        self.humanize_error = humanize_error
        self.generation_prompts: list[str] = []
        self.humanize_options: list[GenerateOptions] = []

    def generate(self, prompt: str, options: GenerateOptions) -> AgentResult:
        if options.append_system:
            self.humanize_options.append(options)
            if self.humanize_error:
                return AgentResult(error=self.humanize_error, error_code="timeout")
            draft = prompt.split("<draft>\n", 1)[1].rsplit("\n</draft>", 1)[0]
            subject, body = draft.split("\n", 1)
            return AgentResult(structured={"subject": subject[len("Subject: "):], "body": self.rewrite(body)}, cost_usd=0.001)
        self.generation_prompts.append(prompt)
        body = self.drafts.pop(0) if len(self.drafts) > 1 else self.drafts[0]
        item = {"subject": "Quick idea", "body": body, "personalization_note": "photos", "low_personalization": False}
        return AgentResult(structured={"variants": [item]}, cost_usd=0.01)


def _run(factory, agent, config=None):
    with factory() as s:
        if config:
            s.add(PartnerSettings(config=config))
        agency = agencies.create_agency(s, AgencyCreate(
            name="Northwind", website="northwind.example", description="Product photos sell the site.",
            contacts=[ContactIn(full_name="Ann Lee", email="ann@northwind.example")],
        ))
        params = gen.GenerationParams(channels=["email"], steps=["initial"])
        job = PartnerGenerationJob(status="queued", provider="claude_code", params=params.to_dict(),
                                   items=[{"agency_id": agency.id, "name": "Northwind", "status": "pending", "reason": None, "errors": [], "created": 0}])
        gen._recount(job, job.items)
        s.add(job)
        s.commit()
        job_id = job.id
    resolved = gen.ResolvedAgent(provider=agent, kind="claude_code", model="sonnet", timeout_sec=10, label="fake")
    job = gen.execute_job(job_id, factory, agent_override=resolved)
    with factory() as s:
        return job, s.scalars(select(OutreachMessage)).all()


def test_job_stores_the_original_and_the_humanized_text(factory):
    agent = ScriptedAgent([PITCH])
    job, rows = _run(factory, agent, {"offer": {"sender_name": "Yuri"}})
    assert job.status == "completed" and len(rows) == 1
    message = rows[0]
    assert message.original_body == PITCH
    assert "lets the photos sell" in message.body and "makes the product photos" not in message.body
    assert message.body.endswith(f"Yuri\n\n{OPT_OUT_LINE}")  # signature before the opt-out line
    assert message.humanize_model == "sonnet" and message.agent_model == "sonnet"
    assert agent.humanize_options[0].model == "sonnet" and agent.humanize_options[0].append_system == hz.skill_text()
    assert message.generation_cost_usd == Decimal("0.0110")  # generation + Humanize
    assert not [w for w in message.warnings if w.startswith("banned_phrase") or w == "dashes"]


def test_humanize_can_be_switched_off(factory):
    agent = ScriptedAgent([PITCH])
    _, rows = _run(factory, agent, {"humanize_enabled": False})
    assert agent.humanize_options == [] and rows[0].original_body is None and rows[0].humanize_model is None
    assert rows[0].body == PITCH


def test_rule_violation_triggers_one_regeneration(factory):
    dirty = PITCH.replace("We are a web", "We leverage a web").replace(", and the checkout", " — and the checkout")
    agent = ScriptedAgent([dirty, PITCH])
    _, rows = _run(factory, agent)
    assert len(agent.generation_prompts) == 2
    assert "broke these rules" in agent.generation_prompts[1] and '"leverage"' in agent.generation_prompts[1]
    assert "dash" in agent.generation_prompts[1]
    assert "dashes" not in rows[0].warnings and rows[0].body.count("leverage") == 0
    assert rows[0].generation_cost_usd == Decimal("0.0220")  # both attempts


def test_violations_left_after_the_retry_become_warnings(factory):
    dirty = PITCH.replace("We are a web", "We leverage a web")
    agent = ScriptedAgent([dirty])
    _, rows = _run(factory, agent)
    assert len(agent.generation_prompts) == 2  # one retry only
    assert "banned_phrase:leverage" in rows[0].warnings and rows[0].status == "draft"


def test_failed_humanize_keeps_the_original_with_a_warning(factory):
    agent = ScriptedAgent([PITCH], humanize_error="Claude Code timed out")
    _, rows = _run(factory, agent)
    assert rows[0].body == PITCH and rows[0].original_body is None and "humanize_failed" in rows[0].warnings


def test_humanize_that_changes_numbers_is_rejected(factory):
    agent = ScriptedAgent([PITCH], rewrite=lambda body: body.replace("10%", "15%"))
    _, rows = _run(factory, agent)
    assert "10%" in rows[0].body and rows[0].original_body is None and "humanize_rejected" in rows[0].warnings


@pytest.mark.asyncio
async def test_settings_api_humanize_and_text_rules(async_client):
    data = (await async_client.get("/api/v1/partner-agencies/settings")).json()
    assert data["humanize_enabled"] is True
    assert data["humanize_models"] == {"claude_code": "sonnet", "cursor": ""}
    assert data["banned_phrases"] == DEFAULT_BANNED_PHRASES and data["signature"] == ""
    saved = (await async_client.put(
        "/api/v1/partner-agencies/settings",
        json={"humanize_enabled": False, "humanize_models": {"claude_code": "opus", "cursor": ""},
              "signature": " Yuri ", "banned_phrases": ["circle back", "Circle back", "touch base"]},
    )).json()
    assert saved["humanize_enabled"] is False and saved["humanize_models"]["claude_code"] == "opus"
    assert saved["signature"] == "Yuri" and saved["banned_phrases"] == ["circle back", "touch base"]
    bad = await async_client.put("/api/v1/partner-agencies/settings", json={"humanize_models": {"claude_code": "gpt-4"}})
    assert bad.status_code == 422
    reset = (await async_client.put("/api/v1/partner-agencies/settings", json={"banned_phrases": DEFAULT_BANNED_PHRASES})).json()
    assert reset["banned_phrases"] == DEFAULT_BANNED_PHRASES


# ---------------------------------------------------------------- greeting and first line


def test_greeting_is_normalized_to_hi_name_comma():
    from app.services.partner_text import normalize_greeting

    assert normalize_greeting("Hi Corbinian\n\nText") == "Hi Corbinian,\n\nText"
    assert normalize_greeting("Hello Ann!\nText") == "Hi Ann,\nText"
    assert normalize_greeting("Hi there\n\nText") == "Hi there,\n\nText"
    assert normalize_greeting("Hi Ann - saw your work") == "Hi Ann, saw your work"
    assert normalize_greeting("Hi we are here") == "Hi we are here"  # not a name
    _, body, _ = check_message(channel="email", step="follow_up_1", subject="Re idea", body="Hi Nick\n\nNudge.")
    assert body.startswith("Hi Nick,\n")


def test_first_line_rules_are_checked_for_the_initial_email():
    from app.services.partner_text import first_line_problems

    retell = ("Hi Nick,\n\nThe Daylight work is a sharp piece of thinking: the product was already winning trials, "
              "so the brand's job was differentiation in a crowded cyber category.")
    assert first_line_problems(retell)  # longer than 20 words
    assert first_line_problems("Hi J,\n\nThe Geppetto positioning works because one story speaks to both.")
    assert first_line_problems("Hi J,\n\nThe Dr. Lime site stands out because it is clear.")
    assert first_line_problems('Hi J,\n\nLove the line "for the developers who build".')  # quotes their text
    assert not first_line_problems("Hi Boris,\n\nThe Re-Ex identity looks great all the way from the app to the website. More.")
    _, _, warnings = check_message(channel="email", step="initial", subject="Quick idea", body=retell + "\n\nWould this help?")
    assert "first_line" in warnings


def test_not_just_is_banned_by_default_and_prompt_rules_avoid_it():
    assert "not just" in DEFAULT_BANNED_PHRASES
    assert "banned_phrase:not just" in text_violations("It is not just a new look.", DEFAULT_BANNED_PHRASES)
    from app.services.partner_prompt import DEFAULT_CHANNEL_RULES, DEFAULT_GENERAL_RULES

    assert "not just" not in DEFAULT_CHANNEL_RULES["email_initial"] and "not just" not in DEFAULT_GENERAL_RULES


def test_initial_email_rules_keep_the_offer_short():
    from app.services.partner_prompt import DEFAULT_CHANNEL_RULES

    rules = DEFAULT_CHANNEL_RULES["email_initial"]
    assert "60 to 90 words" in rules and "125" in rules
    assert "only the commission percentage" in rules and "NDA or non-solicit" in rules
    assert "works because" in rules and "at most 20 words" in rules
    system, user, _ = hz.build_request({}, channel="email", step="initial", subject="S", body="Hi Ann,\n\nX", opt_out_line=OPT_OUT_LINE)
    assert "at most 20 words" in user and "only the commission percentage" in user and '"Hi <first name>,"' in user


def test_subject_rules_reject_jargon_and_our_name():
    from app.services.partner_text import subject_problems

    assert subject_problems("Referral or white-label development", "Pomvix")
    assert subject_problems("White label builds", "Pomvix")
    assert subject_problems("Pomvix for your designs", "Pomvix")
    assert not subject_problems("Development for Daasign projects", "Pomvix")
    _, _, warnings = check_message(channel="email", step="follow_up_1", subject="Referral or white-label development",
                                   body="Hi Ann,\n\nNudge.", company_name="Pomvix")
    assert "subject_terms" in warnings
    _, _, warnings = check_message(channel="email", step="follow_up_1", subject="Builds", body="Hi Ann,\n\nNudge.")
    assert "subject_length" in warnings  # 2 to 5 words
    from app.services.partner_prompt import DEFAULT_CHANNEL_RULES

    assert "never white-label" in DEFAULT_CHANNEL_RULES["email_initial"] and "never our company name" in DEFAULT_CHANNEL_RULES["email_follow_up_1"]
    _, user, _ = hz.build_request({}, channel="email", step="initial", subject="S", body="Hi Ann,\n\nX", opt_out_line=OPT_OUT_LINE)
    assert "never white-label" in user

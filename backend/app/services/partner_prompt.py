"""Prompt building and post-generation checks for partner agency outreach messages.

The prompt template and the rules live in partner settings and can be edited in the UI.
Placeholders in the template: {{general_rules}}, {{channel_rules}}, {{offer}}, {{partnership}},
{{agency}}, {{contact}}, {{channel}}, {{step}}, {{previous_messages}}, {{variants}}.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.services.partner_offers import partnership_block
from app.services.partner_text import (
    SUBJECT_RULE,
    VIOLATION_LABELS,
    apply_signature,
    banned_phrases,
    first_line_problems,
    fix_typography,
    subject_problems,
    normalize_greeting,
    rules_text,
    text_violations,
    word_count,
)

OPT_OUT_LINE = "If this isn't relevant, just reply \"no\" and I won't follow up."
LINKEDIN_NOTE_LIMIT = 200
EMAIL_INITIAL_WORDS = (50, 125)  # hard limits; the prompt aims for 60 to 90
FIRST_LINE_MAX_WORDS = 20

FIRST_LINE_RULE = (
    f"one sentence of at most {FIRST_LINE_MAX_WORDS} words: a genuine reaction to one concrete detail that can be seen in the "
    "result of their work (how a site, identity or product looks, reads or works). Never retell the agency its own project, "
    "brief or positioning, and never quote their texts: they know their work. Never use \"works because\" or \"stands out because\". "
    "No generic praise. Examples of the tone (do not copy them): \"Loved the Donna site. Following a rep's day instead of listing "
    "features is a smart way to sell SaaS.\" / \"The Re-Ex identity looks great all the way from the app to the website.\""
)

DEFAULT_OFFER: dict[str, str] = {
    "company_name": "Pomvix",
    "sender_name": "",
    "platforms_stack": "WordPress, Webflow, Shopify, HubSpot, custom React/Next.js",
    "agencies_page_url": "",
    "services_summary": (
        "White-label web development for marketing and design agencies: we build from the agency's Figma "
        "to launch, under the agency's brand. NDA and a non-solicit commitment; we never contact the agency's clients."
    ),
    "pricing": "",
}

DEFAULT_GENERAL_RULES = """\
- Write in English.
- Greeting: "Hi <first name>," (with a comma) when the contact has a name, also when the email goes to the agency's general inbox; "Hi there," when there is no named contact.
- Introduce us only as "a web development studio". Never call us small, solo, one-person or a team, and never mention our size.
- Use only facts from the agency data below. Never invent projects, clients, posts or numbers.
- If the description has few concrete details, write more neutrally and set low_personalization to true.
- personalization_note: one sentence saying which detail you used (or why there was none).
- Sound like a person writing one message, not a template. No flattery, no buzzwords, no emojis."""

DEFAULT_CHANNEL_RULES: dict[str, str] = {
    "email_initial": f"""\
- Aim for 60 to 90 words, never more than 125. Plain text.
- First line (after the greeting): {FIRST_LINE_RULE}
- Take the detail from the description. If it gives no detail you could honestly react to, do not invent one: write a neutral first line and set low_personalization to true.
- Then, short: who we are and how we can work with the agency. Each format from the partnership section in one short phrase, in its order. Of the terms, mention only the commission percentage. Do not mention the duration, hosting or license exclusions, sending design requests back, NDA or non-solicit: they are on the page behind the link and are discussed after a reply.
  Example body (do not copy it word for word): "We're Pomvix, a web development studio. We can build projects under your brand, or you can introduce a client to us and get <percent>% of what they pay us. Details: <our page for agencies>" (the percentage and the link come from the sections below)
- End with one simple yes/no question that fits every format you mentioned, not only one of them, e.g. "Would any of this be useful for your projects?". Do not ask for a call.
- At most one link, no attachments.
- The last line must be exactly: {OPT_OUT_LINE}
- subject: {SUBJECT_RULE}. Good: "Development for your designs". Bad: "Referral or white-label development".""",
    "email_follow_up_1": f"""\
- 1 or 2 sentences. A light nudge in the same thread; do not repeat the main pitch.
- subject: reuse the initial subject idea (it will be sent as a reply): {SUBJECT_RULE}.""",
    "email_follow_up_2": f"""\
- The last email of the sequence: offer something useful (a short work example or a short video walkthrough) and close politely.
- 2 to 4 sentences. At most one link.
- subject: {SUBJECT_RULE} (it will be sent as a reply).""",
    "linkedin_note": f"""\
- A LinkedIn connection request note: at most {LINKEDIN_NOTE_LIMIT} characters including spaces.
- A reason to connect plus one line about who we are. No pitch for services, no links.
- No subject.""",
    "linkedin_dm": """\
- Sent after the connection request is accepted. 2 or 3 sentences.
- Do not duplicate the email; you may mention that you also emailed.
- No subject.""",
}

DEFAULT_PROMPT_TEMPLATE = """\
You write B2B outreach messages from {{offer_company}} to marketing and design agencies.

General rules:
{{general_rules}}

Rules for this message ({{channel}}, step {{step}}):
{{channel_rules}}

Write {{variants}} distinct variant(s).

Our offer:
{{offer}}

Partnership formats:
{{partnership}}

Agency:
{{agency}}

Contact:
{{contact}}

Previous messages to this agency (oldest first):
{{previous_messages}}
"""

SYSTEM_PROMPT = (
    "You are a careful B2B copywriter. You only use facts you are given and you follow length limits exactly. "
    "You answer with the requested JSON only."
)

# Warnings that block approval until the draft is edited or regenerated.
BLOCKING_WARNINGS = frozenset({"note_too_long", "missing_subject", "empty_body"})

WARNING_LABELS = {
    "note_too_long": f"LinkedIn note is longer than {LINKEDIN_NOTE_LIMIT} characters",
    "missing_subject": "Email has no subject",
    "empty_body": "Message is empty",
    "multiple_links": "More than one link",
    "opt_out_added": "Opt-out line was missing and has been added",
    "subject_length": "Subject should be 2–5 words",
    "links_in_note": "LinkedIn note should not contain links",
    "self_description": "Describes us as small, solo or a team; we are “a web development studio”",
    "word_count": f"Initial email should be {EMAIL_INITIAL_WORDS[0]}–{EMAIL_INITIAL_WORDS[1]} words",
    "humanize_failed": "Humanize pass failed; this is the original draft",
    "humanize_rejected": "Humanize pass changed facts, links or length; the original draft was kept",
    **VIOLATION_LABELS,
}

# How we must not describe ourselves (non-blocking warning).
_SELF_DESCRIPTION_RE = re.compile(
    r"\b(solo|one[- ]person|one[- ]man|small (?:web |dev |development )?(?:studio|team|agency|shop|company)|"
    r"(?:our|my) (?:small )?team|we(?:'re| are) a (?:small )?team|(?:web |dev |development |engineering )team)\b",
    re.IGNORECASE,
)


def company_name(config: dict) -> str:
    return ((config.get("offer") or {}).get("company_name") or DEFAULT_OFFER["company_name"]).strip()


def rules_key(channel: str, step: str) -> str:
    return f"{channel}_{step}" if channel == "email" else channel


def channel_rules(config: dict, channel: str, step: str) -> str:
    rules = {**DEFAULT_CHANNEL_RULES, **(config.get("channel_rules") or {})}
    return rules.get(rules_key(channel, step)) or rules.get(channel) or ""


def message_schema(channel: str, offer_keys: list[str] | None = None) -> dict[str, Any]:
    """Agent answer: {"variants": [{subject?, body, personalization_note, low_personalization, offer_emphasis?}]}.

    offer_emphasis (the lead partnership format) is asked for when offer_keys is not empty.
    """
    item: dict[str, Any] = {
        "type": "object",
        "properties": {
            "body": {"type": "string"},
            "personalization_note": {"type": "string"},
            "low_personalization": {"type": "boolean"},
        },
        "required": ["body", "personalization_note", "low_personalization"],
        "additionalProperties": False,
    }
    if channel == "email":
        item["properties"] = {"subject": {"type": "string"}, **item["properties"]}
        item["required"] = ["subject", *item["required"]]
    if offer_keys:
        item["properties"]["offer_emphasis"] = {"type": "string", "enum": list(offer_keys)}
        item["required"] = [*item["required"], "offer_emphasis"]
    return {
        "type": "object",
        "properties": {"variants": {"type": "array", "items": item}},
        "required": ["variants"],
        "additionalProperties": False,
    }


def _block(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def agency_facts(agency) -> dict[str, Any]:
    return {
        "name": agency.name,
        "website": agency.website,
        "country": agency.country,
        "size": agency.size_range,
        "platforms": list(agency.platforms or []),
        "services": agency.services,
        "description": agency.description,
        "fit_notes": agency.fit_notes,
        "partnership_interest": list(agency.partnership_interest or []),
        "partnership_notes": agency.partnership_notes,
    }


def contact_facts(contact, to_general_inbox: bool = False) -> dict[str, Any]:
    if contact is None:
        return {"name": None, "role": None, "note": 'No named contact: greet with "Hi there".'}
    facts: dict[str, Any] = {"name": contact.full_name, "role": contact.role}
    if to_general_inbox:
        facts["note"] = (
            "This email goes to the agency's general inbox because we have no personal address. "
            "Still greet this person by first name."
        )
    return facts


def build_prompt(
    config: dict,
    *,
    agency,
    contact,
    channel: str,
    step: str,
    previous_messages: list[dict[str, Any]],
    variants: int,
    offer_mode: str = "auto",
    previous_lead: str | None = None,
    to_general_inbox: bool = False,
    feedback: str | None = None,
) -> tuple[str, str]:
    """Return (system, user) prompts.

    offer_mode: "auto", "all" or a partnership model key; previous_lead is the format
    the initial email led with (for follow-up 2). The hard text rules always go into the
    system prompt, whatever the template says. feedback: the rules the previous attempt broke.
    """
    offer = {**DEFAULT_OFFER, **{k: v for k, v in (config.get("offer") or {}).items() if v not in (None,)}}
    template = config.get("prompt_template") or DEFAULT_PROMPT_TEMPLATE
    values = {
        "offer_company": offer.get("company_name") or "our company",
        "general_rules": config.get("general_rules") or DEFAULT_GENERAL_RULES,
        "channel_rules": channel_rules(config, channel, step),
        "channel": channel,
        "step": step,
        "variants": str(variants),
        "offer": _block({key: value for key, value in offer.items() if value}),
        "partnership": partnership_block(
            config, mode=offer_mode, agency=agency, channel=channel, step=step, previous_lead=previous_lead
        ),
        "agency": _block(agency_facts(agency)),
        "contact": _block(contact_facts(contact, to_general_inbox)),
        "previous_messages": _block(previous_messages) if previous_messages else "None.",
    }
    user = re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: values.get(m.group(1), m.group(0)), template)
    if feedback:
        user += f"\n\nYour previous answer broke these rules: {feedback}. Write it again without breaking any rule.\n"
    return f"{SYSTEM_PROMPT}\n\n{rules_text(config)}", user


# ---------------------------------------------------------------- checks

_LINK_RE = re.compile(r"(?:https?://|www\.)[^\s<>()\"']+", re.IGNORECASE)


def count_links(text: str) -> int:
    return len(_LINK_RE.findall(text or ""))


def check_message(
    *,
    channel: str,
    step: str,
    subject: str | None,
    body: str,
    opt_out_line: str = OPT_OUT_LINE,
    phrases: list[str] | None = None,
    signature: str | None = None,
    company_name: str | None = None,
) -> tuple[str | None, str, list[str]]:
    """Normalize a generated or edited message and list its warnings.

    Returns (subject, body, warnings). Quotes, ellipses and non-breaking spaces are fixed;
    the opt-out line is appended to an initial email that lacks it, and the signature goes
    on its own line of an email. Text rule violations (dashes, banned phrases, ...) are warnings.
    """
    warnings: list[str] = []
    body = normalize_greeting(fix_typography(body or "").strip())
    subject = fix_typography(subject or "").strip() or None
    if channel != "email":
        subject = None
    if not body:
        warnings.append("empty_body")
    if channel == "email":
        if not subject:
            warnings.append("missing_subject")
        elif not 2 <= len(subject.split()) <= 5:
            warnings.append("subject_length")
        if subject and subject_problems(subject, company_name):
            warnings.append("subject_terms")
        if step == "initial" and body and opt_out_line and _normalize(opt_out_line) not in _normalize(body):
            body = f"{body}\n\n{opt_out_line}"
            warnings.append("opt_out_added")
        if step == "initial" and body:
            words = word_count(body, exclude=(opt_out_line, signature or ""))
            if not EMAIL_INITIAL_WORDS[0] <= words <= EMAIL_INITIAL_WORDS[1]:
                warnings.append("word_count")
            if first_line_problems(body, FIRST_LINE_MAX_WORDS):
                warnings.append("first_line")
    if _SELF_DESCRIPTION_RE.search(body):
        warnings.append("self_description")
    links = count_links(body)
    if channel == "linkedin_note":
        if len(body) > LINKEDIN_NOTE_LIMIT:
            warnings.append("note_too_long")
        if links:
            warnings.append("links_in_note")
    elif links > 1:
        warnings.append("multiple_links")
    violations = text_violations(f"{subject or ''}\n{body}", phrases if phrases is not None else banned_phrases({}))
    warnings.extend(item for item in violations if item not in warnings)
    if channel == "email" and body:
        body = apply_signature(body, signature or "", opt_out_line if step == "initial" else None)
    return subject, body, warnings


def _normalize(text: str) -> str:
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    return " ".join(text.lower().split())


def is_blocking(warnings: list[str] | None) -> bool:
    return bool(set(warnings or []) & BLOCKING_WARNINGS)

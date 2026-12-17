"""Partnership models (formats of working together) and how they enter the outreach prompt.

The list is configurable in Settings → Partner Outreach. Terms are written by the user;
`{{name}}` placeholders in terms are filled from the model's numeric params, so the agent
gets concrete numbers and is told never to invent any others.
"""

from __future__ import annotations

import copy
import re
from typing import Any

PARTNERSHIP_UNKNOWN = "unknown"
OFFER_MODES = ("auto", "all")  # plus any enabled model key
MAX_MODELS = 12

KEY_RE = re.compile(r"[a-z][a-z0-9_]{1,31}")
PARAM_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")

DEFAULT_PARTNERSHIP_MODELS: list[dict[str, Any]] = [
    {
        "key": "white_label",
        "name": "White-label",
        "description": (
            "We build under the agency's brand, from their designs and specs to launch. "
            "The agency manages the client and adds its own markup."
        ),
        "terms": (
            "- We never contact the agency's client.\n"
            "- NDA and non-solicit are signed before the project starts.\n"
            "- The agency owns the client relationship and sets its own markup."
        ),
        "params": {},
        "enabled": True,
        "order": 1,
    },
    {
        "key": "referral",
        "name": "Referral",
        "description": (
            "The agency introduces us to its client, we work with the client directly "
            "and pay the agency a commission."
        ),
        "terms": (
            "- Commission: {{percent}}% of the invoices the client has paid us, excluding third-party costs "
            "such as hosting and licenses.\n"
            "- Commission is paid for {{months}} months.\n"
            "- Each payment is made within {{payout_days}} days after the client pays us.\n"
            "- The referral is recorded by an intro email from the agency with us in CC.\n"
            "- We never offer this client design or marketing and send such requests back to the agency; "
            "we recommend the agency to our own clients who need design or marketing."
        ),
        "params": {"percent": 10, "months": 12, "payout_days": 14},
        "enabled": True,
        "order": 2,
    },
]

# Ordering hints for Auto mode when the agency has not told us what it prefers.
AUTO_GUIDANCE = """\
- A design or branding studio without its own development and project management → lead with referral.
- A marketing or web agency that sells websites and apps to its clients itself → lead with white_label.
- Unclear → present the formats as equals in the order listed."""


def default_models() -> list[dict[str, Any]]:
    return copy.deepcopy(DEFAULT_PARTNERSHIP_MODELS)


def configured_models(config: dict) -> list[dict[str, Any]]:
    """All models (enabled or not) sorted by order; the defaults until the user saves a list."""
    stored = config.get("partnership_models")
    models = copy.deepcopy(stored) if stored else default_models()
    return sorted(models, key=lambda item: (int(item.get("order") or 0), item.get("key") or ""))


def enabled_models(config: dict) -> list[dict[str, Any]]:
    return [item for item in configured_models(config) if item.get("enabled")]


def model_keys(config: dict) -> list[str]:
    return [item["key"] for item in configured_models(config)]


def _number(value: Any) -> str:
    number = float(value)
    return str(int(number)) if number.is_integer() else f"{number:g}"


def render_terms(model: dict[str, Any]) -> str:
    params = model.get("params") or {}
    return PARAM_RE.sub(lambda m: _number(params[m.group(1)]) if m.group(1) in params else m.group(0), model.get("terms") or "")


def validate_models(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Clean a list from the settings form. Raises ValueError with a readable message."""
    if len(models) > MAX_MODELS:
        raise ValueError(f"At most {MAX_MODELS} partnership models")
    seen: set[str] = set()
    out = []
    for index, raw in enumerate(models):
        key = str(raw.get("key") or "").strip().lower()
        if not KEY_RE.fullmatch(key):
            raise ValueError(f"Key '{key[:40]}' must be 2–32 characters: lowercase letters, digits and _")
        if key == PARTNERSHIP_UNKNOWN or key in OFFER_MODES:
            raise ValueError(f"'{key}' is reserved")
        if key in seen:
            raise ValueError(f"Duplicate key: {key}")
        seen.add(key)
        name = str(raw.get("name") or "").strip()
        if not name or len(name) > 64:
            raise ValueError(f"{key}: name is required (up to 64 characters)")
        description = str(raw.get("description") or "").strip()
        if not description or len(description) > 1000:
            raise ValueError(f"{key}: a short description is required (up to 1000 characters)")
        terms = str(raw.get("terms") or "").strip()
        if len(terms) > 4000:
            raise ValueError(f"{key}: terms are limited to 4000 characters")
        params: dict[str, float | int] = {}
        for name_, value in (raw.get("params") or {}).items():
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", str(name_)):
                raise ValueError(f"{key}: bad parameter name '{str(name_)[:40]}'")
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{key}: {name_} must be a number") from None
            if not 0 <= number <= 100000:
                raise ValueError(f"{key}: {name_} is out of range")
            params[str(name_)] = int(number) if number.is_integer() else number
        missing = sorted({m.group(1) for m in PARAM_RE.finditer(terms)} - set(params))
        if missing:
            raise ValueError(f"{key}: terms use {', '.join('{{' + item + '}}' for item in missing)} without a value")
        out.append(
            {
                "key": key,
                "name": name,
                "description": description,
                "terms": terms,
                "params": params,
                "enabled": bool(raw.get("enabled", True)),
                "order": index + 1,  # list position is the order
            }
        )
    return out


def check_offer_mode(config: dict, mode: str | None) -> str:
    mode = (mode or "auto").strip()
    if mode in OFFER_MODES:
        return mode
    if mode in {item["key"] for item in enabled_models(config)}:
        return mode
    raise ValueError(f"Unknown or disabled partnership model: {mode[:40]}")


def interest_keys(agency, config: dict) -> list[str]:
    """Enabled formats the agency told us it is interested in, in settings order."""
    interest = set(agency.partnership_interest or [])
    return [item["key"] for item in enabled_models(config) if item["key"] in interest]


def presented_models(config: dict, mode: str) -> list[dict[str, Any]]:
    models = enabled_models(config)
    if mode not in OFFER_MODES:
        return [item for item in models if item["key"] == mode]
    return models


def forced_lead(config: dict, mode: str, agency) -> str | None:
    """The lead format when it is decided before generation; None when the agent chooses."""
    models = presented_models(config, mode)
    if not models:
        return None
    if mode not in OFFER_MODES:
        return mode
    if mode == "auto":
        interest = interest_keys(agency, config)
        return interest[0] if interest else None
    return models[0]["key"]  # "all": settings order


def emphasis_keys(config: dict, mode: str, channel: str) -> list[str]:
    """Allowed values for the agent's offer_emphasis; empty when the message names no format."""
    if channel == "linkedin_note":
        return []
    return [item["key"] for item in presented_models(config, mode)]


def _format_lines(models: list[dict[str, Any]]) -> str:
    blocks = []
    for index, model in enumerate(models, start=1):
        lines = [f"{index}. {model['name']} (key: {model['key']})", f"   What it is: {model['description']}"]
        terms = render_terms(model).strip()
        if terms:
            lines.append("   Terms:")
            lines.extend(f"   {line}" for line in terms.splitlines() if line.strip())
        blocks.append("\n".join(lines))
    return "\n".join(blocks)


def partnership_block(
    config: dict,
    *,
    mode: str,
    agency,
    channel: str,
    step: str,
    previous_lead: str | None = None,
) -> str:
    """The {{partnership}} part of the prompt for one message."""
    if channel == "linkedin_note":
        return "Do not mention partnership formats, terms, prices or services in a connection note."
    models = presented_models(config, mode)
    if not models:
        return "No partnership formats are configured; describe the offer only as given above."
    names = {item["key"]: item["name"] for item in models}
    parts = [
        "Formats of working together. Use only these terms: never invent percentages, durations, prices, "
        "guarantees or promises that are not written here.",
        _format_lines(models),
        "",
    ]

    lead = forced_lead(config, mode, agency)
    if mode not in OFFER_MODES:
        parts.append(f"Present only the {names[mode]} format.")
    elif mode == "all":
        parts.append("Present the formats as equals, in the order listed.")
    elif lead:
        interested = interest_keys(agency, config)
        told = ", ".join(names[key] for key in interested if key in names)
        parts.append(f"The agency told us it is interested in: {told}. Lead with {names[lead]}.")
    elif len(models) > 1:
        parts.append(
            "Choose the lead format from the agency's description, services, size and fit notes:\n"
            + AUTO_GUIDANCE
            + "\nState your choice and the reason in one short clause in personalization_note."
        )

    if channel == "email" and step == "initial":
        if len(models) > 1:
            percent = next((item["params"]["percent"] for item in models if "percent" in (item.get("params") or {})), None)
            reward = f"get {_number(percent)}% of what they pay us" if percent is not None else "we take it from there"
            parts.append(
                "Mention every format above in one short phrase each, in one or two short sentences in total, the lead format first. "
                "Of the terms, mention only the commission percentage; leave everything else for the page behind the link and the reply. "
                f'Example: "We can build projects under your brand, or you can introduce a client to us and {reward}." '
                'The closing question must fit every format, not only the lead one, '
                'e.g. "Would either of these be useful for you?", not a question about outsourcing development only.'
            )
        else:
            parts.append("Describe this format in one short sentence.")
    elif channel == "email" and step == "follow_up_1":
        parts.append("Do not re-pitch the formats; this is a light nudge.")
    elif channel == "email" and step == "follow_up_2":
        second = _second_format(models, previous_lead)
        if second:
            parts.append(f"You may put the emphasis on {names[second]}, the format that came second in the first email.")
    elif channel == "linkedin_dm":
        parts.append("You may briefly mention that the ways of working together are flexible; do not list terms.")

    keys = emphasis_keys(config, mode, channel)
    if keys:
        parts.append(f"Set offer_emphasis to the key of the format the message leads with ({', '.join(keys)}).")
    return "\n".join(parts).strip()


def _second_format(models: list[dict[str, Any]], previous_lead: str | None) -> str | None:
    keys = [item["key"] for item in models]
    if len(keys) < 2:
        return None
    if previous_lead in keys:
        return next(key for key in keys if key != previous_lead)
    return keys[1]

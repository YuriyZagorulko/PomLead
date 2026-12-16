"""Deterministic fake agent output for POMLEAD_MOCK_PROVIDERS=1 (no usage consumed)."""

from __future__ import annotations

import json
from typing import Any

_SAMPLE_TEXT = {
    "subject": "Quick question",
    "body": (
        "Hi there,\n\nSaw your recent launch and liked how clean the build was. "
        "We're Pomvix, a small dev team that builds white-label sites for agencies, from your Figma to launch, "
        "under NDA and with a non-solicit, so we never talk to your clients.\n\n"
        "Do you ever outsource development when you have more projects than hands?"
    ),
    "personalization_note": "Mock mode: no real agent was called.",
}


def sample_from_schema(schema: dict[str, Any], key: str = "") -> Any:
    kind = schema.get("type")
    if kind == "object":
        return {name: sample_from_schema(sub, name) for name, sub in (schema.get("properties") or {}).items()}
    if kind == "array":
        count = max(1, int(schema.get("minItems", 1)))
        return [sample_from_schema(schema.get("items") or {"type": "string"}, key) for _ in range(count)]
    if kind == "boolean":
        return key == "low_personalization"
    if kind in ("integer", "number"):
        return 1
    return _SAMPLE_TEXT.get(key, "mock")


def mock_structured_json(prompt_text: str) -> str:
    """Find the JSON Schema embedded in an instruction and answer with a matching object."""
    marker = "JSON Schema:"
    start = prompt_text.find(marker)
    schema: dict[str, Any] = {"type": "object", "properties": {"body": {"type": "string"}}}
    if start != -1:
        decoder = json.JSONDecoder()
        rest = prompt_text[start + len(marker) :].lstrip()
        try:
            schema, _ = decoder.raw_decode(rest)
        except json.JSONDecodeError:
            pass
    return json.dumps(sample_from_schema(schema))

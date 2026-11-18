"""Regression: discovery must not require Brave Search API."""

from __future__ import annotations

from pathlib import Path


def test_no_brave_mandatory_error_strings_in_backend():
    root = Path(__file__).resolve().parents[1] / "app"
    forbidden = (
        "Search API integration is disabled",
        "Configure Search API (Brave)",
        "No agency URLs to crawl. Configure Search API",
    )
    for path in root.rglob("*.py"):
        text = path.read_text()
        for phrase in forbidden:
            assert phrase not in text, f"{phrase!r} found in {path.relative_to(root.parent)}"

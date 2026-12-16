"""Enumerations for the Partner Agencies section.

Values are stored as plain strings guarded by CHECK constraints, the same
approach the CRM outreach tables use.
"""

from __future__ import annotations

SIZE_RANGES = ("1", "2-9", "10-49", "50+")
PLATFORMS = ("WordPress", "Webflow", "Shopify", "HubSpot", "Custom/React", "Other")
SOURCES = ("Clutch", "LinkedIn", "Google", "Referral", "Other")
PRIORITIES = ("A", "B", "C")

STAGES = (
    "new",
    "researched",
    "contacted",
    "follow_up_1_sent",
    "follow_up_2_sent",
    "no_response",
    "replied",
    "call_booked",
    "call_done",
    "test_project",
    "partner",
    "not_now",
    "not_interested",
    "do_not_contact",
)

CONTACT_ROLES = ("Founder", "CEO", "Head of Delivery", "Project Manager", "Other")
EMAIL_STATUSES = ("unknown", "verified", "invalid", "bounced")

CHANNELS = ("email", "linkedin_note", "linkedin_dm")
SEQUENCE_STEPS = ("initial", "follow_up_1", "follow_up_2", "custom")
# "sending" marks a message claimed by the sender just before SMTP;
# "needs_review" marks one whose send outcome is unknown after a crash.
MESSAGE_STATUSES = ("draft", "approved", "scheduled", "sending", "sent", "failed", "cancelled", "needs_review")
AGENT_PROVIDERS = ("cursor", "claude_code")

ACTIVITY_TYPES = (
    "note",
    "stage_change",
    "email_sent",
    "email_reply",
    "email_bounce",
    "linkedin_request_sent",
    "linkedin_message_sent",
    "call_booked",
    "call_done",
    "partnership_change",
)

# Activities a user may log by hand from the card, and the stage each one implies.
MANUAL_EVENT_STAGES: dict[str, str | None] = {
    "note": None,
    "call_booked": "call_booked",
    "call_done": "call_done",
}

# Empty by default; the user fills restricted_email_countries in settings if needed.
DEFAULT_RESTRICTED_EMAIL_COUNTRIES: tuple[str, ...] = ()

# Calendar days (Europe/Kyiv) are the user's working days.
USER_TIMEZONE = "Europe/Kyiv"


def check_in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


# Default model is chosen per channel + step; follow-ups share one slot per channel.
MODEL_SLOTS = ("email_initial", "email_follow_up", "linkedin_note", "linkedin_dm")


def model_slot(channel: str, step: str) -> str:
    if channel == "email":
        return "email_initial" if step == "initial" else "email_follow_up"
    return channel

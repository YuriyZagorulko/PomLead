"""Single entry point for persisting new Saved Search rows (user-initiated API only)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.lead_search import LeadSearchProfile


def new_lead_search_profile(
    *,
    name: str,
    description: str,
    config_json: str,
) -> LeadSearchProfile:
    """Construct a Saved Search profile. Call only from explicit user API actions."""
    return LeadSearchProfile(
        name=name.strip(),
        description=description.strip(),
        config_json=config_json,
    )


async def add_lead_search_profile(session: AsyncSession, profile: LeadSearchProfile) -> LeadSearchProfile:
    session.add(profile)
    await session.flush()
    return profile

"""Persist People Search saved strategies (user-initiated API only)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.people_search import PeopleSearchProfile


def new_people_search_profile(*, name: str, description: str, config_json: str) -> PeopleSearchProfile:
    return PeopleSearchProfile(
        name=name.strip(),
        description=description.strip(),
        config_json=config_json,
    )


async def add_people_search_profile(session: AsyncSession, profile: PeopleSearchProfile) -> PeopleSearchProfile:
    session.add(profile)
    await session.flush()
    return profile

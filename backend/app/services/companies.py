from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.domain import normalize_domain, slugify_tag
from app.models import Company, Tag


async def get_or_create_tags(session: AsyncSession, names: list[str]) -> list[Tag]:
    tags: list[Tag] = []
    for name in names:
        n = name.strip()
        if not n:
            continue
        slug = slugify_tag(n)
        result = await session.execute(select(Tag).where(Tag.slug == slug))
        tag = result.scalar_one_or_none()
        if not tag:
            tag = Tag(name=n, slug=slug)
            session.add(tag)
            await session.flush()
        tags.append(tag)
    return tags


async def find_duplicate_company(session: AsyncSession, domain: str | None, exclude_id: int | None = None) -> Company | None:
    if not domain:
        return None
    q = select(Company).where(Company.normalized_domain == domain)
    if exclude_id:
        q = q.where(Company.id != exclude_id)
    result = await session.execute(q)
    return result.scalar_one_or_none()


async def load_company(session: AsyncSession, company_id: int) -> Company | None:
    result = await session.execute(
        select(Company).options(selectinload(Company.tags)).where(Company.id == company_id)
    )
    return result.scalar_one_or_none()

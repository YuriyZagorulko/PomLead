"""Source tag for records discovered via other companies' case studies.

Adds an optional slug on crm_tags and the system tag
``from_other_companies_cases`` ("From Other Companies' Cases").
Existing Cleveroad tag rows and their assignments are left in place.
Links are added only when a company, person, or project has its own
case-study, portfolio, client-project, or testimonial evidence from a
publisher other than Cleveroad. Association with a tagged company is not
enough. Downgrade removes this tag and its links, then drops the slug column.

Revision ID: 021_crm_other_company_case_tag
Revises: 020_crm_linkedin_outreach
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "021_crm_other_company_case_tag"
down_revision = "020_crm_linkedin_outreach"
branch_labels = None
depends_on = None

_SLUG = "from_other_companies_cases"


def _assign_existing(connection) -> None:
    from app.services.crm_tags import is_other_companies_case_origin

    tag_id = connection.execute(sa.text("SELECT id FROM crm_tags WHERE slug = :slug"), {"slug": _SLUG}).scalar()
    if tag_id is None:
        return
    specs = (
        ("crm_companies", "crm_company_tags", "company_id", "uq_crm_company_tags_company_tag", True),
        ("crm_people", "crm_person_tags", "person_id", "uq_crm_person_tags_person_tag", False),
        ("crm_projects", "crm_project_tags", "project_id", "uq_crm_project_tags_project_tag", True),
    )
    for source_table, link_table, entity_column, constraint, has_website in specs:
        website_sql = "website" if has_website else "NULL"
        rows = connection.execute(
            sa.text(
                f"""
                SELECT id, source, provenance_json, custom_fields_json, sources_json, {website_sql} AS website
                FROM {source_table}
                """
            )
        ).mappings()
        for row in rows:
            if not is_other_companies_case_origin(
                row["provenance_json"],
                row["custom_fields_json"],
                row["source"],
                row["sources_json"],
                row["website"],
            ):
                continue
            connection.execute(
                sa.text(
                    f"""
                    INSERT INTO {link_table} ({entity_column}, tag_id, source, created_at)
                    VALUES (:entity_id, :tag_id, 'import', now())
                    ON CONFLICT ON CONSTRAINT {constraint} DO NOTHING
                    """
                ),
                {"entity_id": row["id"], "tag_id": tag_id},
            )


def upgrade() -> None:
    op.add_column("crm_tags", sa.Column("slug", sa.String(length=128), nullable=True))
    op.create_unique_constraint("uq_crm_tags_slug", "crm_tags", ["slug"])
    op.execute(
        """
        INSERT INTO crm_tags (name, normalized_name, slug, color, description, tag_type, is_system, created_at, updated_at)
        VALUES (
            'From Other Companies'' Cases',
            'from other companies'' cases',
            'from_other_companies_cases',
            '#3d6f8f',
            'Records discovered through case studies, portfolios, client projects, or testimonials published by companies other than Cleveroad',
            'source',
            true,
            now(),
            now()
        )
        ON CONFLICT (normalized_name) DO UPDATE
        SET slug = COALESCE(crm_tags.slug, EXCLUDED.slug),
            is_system = true
        """
    )
    _assign_existing(op.get_bind())


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM crm_tags
        WHERE slug = 'from_other_companies_cases'
        """
    )
    op.drop_constraint("uq_crm_tags_slug", "crm_tags", type_="unique")
    op.drop_column("crm_tags", "slug")

"""CRM tags for companies, people, and projects.

Adds the shared tag catalog and assigns the system tag Cleveroad to records
whose existing provenance, custom fields, or source already say Cleveroad.
No other CRM columns are updated. Downgrade drops the tag tables only.

Revision ID: 019_crm_tags
Revises: 018_crm_enrichment
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "019_crm_tags"
down_revision = "018_crm_enrichment"
branch_labels = None
depends_on = None


def _link_table(table: str, entity_column: str, entity_target: str, unique_name: str, index_name: str) -> None:
    op.create_table(
        table,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(entity_column, sa.Integer(), sa.ForeignKey(entity_target, ondelete="CASCADE"), nullable=False),
        sa.Column("tag_id", sa.Integer(), sa.ForeignKey("crm_tags.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False, server_default="user"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint(entity_column, "tag_id", name=unique_name),
    )
    op.create_index(index_name, table, ["tag_id"])


def upgrade() -> None:
    op.create_table(
        "crm_tags",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("normalized_name", sa.String(length=128), nullable=False),
        sa.Column("color", sa.String(length=16), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tag_type", sa.String(length=64), nullable=True),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("normalized_name", name="uq_crm_tags_normalized_name"),
    )
    op.create_index("ix_crm_tags_normalized_name", "crm_tags", ["normalized_name"])
    _link_table(
        "crm_company_tags",
        "company_id",
        "crm_companies.id",
        "uq_crm_company_tags_company_tag",
        "ix_crm_company_tags_tag_id",
    )
    _link_table(
        "crm_person_tags",
        "person_id",
        "crm_people.id",
        "uq_crm_person_tags_person_tag",
        "ix_crm_person_tags_tag_id",
    )
    _link_table(
        "crm_project_tags",
        "project_id",
        "crm_projects.id",
        "uq_crm_project_tags_project_tag",
        "ix_crm_project_tags_tag_id",
    )
    op.execute(
        """
        INSERT INTO crm_tags (name, normalized_name, color, description, tag_type, is_system, created_at, updated_at)
        VALUES ('Cleveroad', 'cleveroad', '#1f6f54', 'Records imported from Cleveroad research', 'source', true, now(), now())
        ON CONFLICT (normalized_name) DO NOTHING
        """
    )
    for table, entity, source_table in (
        ("crm_company_tags", "company", "crm_companies"),
        ("crm_person_tags", "person", "crm_people"),
        ("crm_project_tags", "project", "crm_projects"),
    ):
        op.execute(
            f"""
            INSERT INTO {table} ({entity}_id, tag_id, source, created_at)
            SELECT row.id, tag.id, 'import', now()
            FROM {source_table} AS row
            JOIN crm_tags AS tag ON tag.normalized_name = 'cleveroad'
            WHERE row.provenance_json ILIKE '%cleveroad%'
               OR row.custom_fields_json ILIKE '%cleveroad%'
               OR coalesce(row.source, '') ILIKE '%cleveroad%'
            ON CONFLICT ON CONSTRAINT uq_{table}_{entity}_tag DO NOTHING
            """
        )


def downgrade() -> None:
    op.drop_index("ix_crm_project_tags_tag_id", table_name="crm_project_tags")
    op.drop_table("crm_project_tags")
    op.drop_index("ix_crm_person_tags_tag_id", table_name="crm_person_tags")
    op.drop_table("crm_person_tags")
    op.drop_index("ix_crm_company_tags_tag_id", table_name="crm_company_tags")
    op.drop_table("crm_company_tags")
    op.drop_index("ix_crm_tags_normalized_name", table_name="crm_tags")
    op.drop_table("crm_tags")

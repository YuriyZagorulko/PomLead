"""contact enrichment schema

Revision ID: 003_enrichment
Revises: 002_discovery
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_enrichment"
down_revision: Union[str, None] = "002_discovery"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("contacts", sa.Column("normalized_role", sa.String(length=64), nullable=True))
    op.add_column("contacts", sa.Column("priority_score", sa.Integer(), nullable=True))
    op.add_column("contacts", sa.Column("priority_explanation", sa.Text(), nullable=True))
    op.add_column("contacts", sa.Column("manual_lock", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("contacts", sa.Column("do_not_contact", sa.Boolean(), server_default="false", nullable=False))
    op.create_index("ix_contacts_normalized_role", "contacts", ["normalized_role"])

    op.create_table(
        "contact_emails",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("contact_id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("email_status", sa.String(length=32), nullable=False),
        sa.Column("discovery_provider", sa.String(length=64), nullable=True),
        sa.Column("discovery_method", sa.String(length=64), nullable=True),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_provider", sa.String(length=64), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=True),
        sa.Column("verification_score", sa.Integer(), nullable=True),
        sa.Column("last_verification_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_primary", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("audit_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_contact_emails_email"),
    )
    op.create_index("ix_contact_emails_contact_id", "contact_emails", ["contact_id"])

    op.create_table(
        "email_verification_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("contact_email_id", sa.Integer(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("raw_json", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["contact_email_id"], ["contact_emails.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_verification_history_email", "email_verification_history", ["email"])

    op.create_table(
        "contact_discovery_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("progress_message", sa.Text(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("companies_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("results_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "contact_discovery_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("first_name", sa.String(length=128), nullable=True),
        sa.Column("last_name", sa.String(length=128), nullable=True),
        sa.Column("job_title", sa.String(length=256), nullable=True),
        sa.Column("normalized_role", sa.String(length=64), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("linkedin_url", sa.String(length=1024), nullable=True),
        sa.Column("discovery_provider", sa.String(length=64), nullable=True),
        sa.Column("discovery_method", sa.String(length=64), nullable=True),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("email_status", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=True),
        sa.Column("verification_score", sa.Integer(), nullable=True),
        sa.Column("verification_provider", sa.String(length=64), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("priority_score", sa.Integer(), nullable=True),
        sa.Column("priority_explanation", sa.Text(), nullable=True),
        sa.Column("audit_json", sa.Text(), nullable=True),
        sa.Column("import_status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("contact_id", sa.Integer(), nullable=True),
        sa.Column("discovered_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["contact_discovery_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_contact_discovery_results_job_id", "contact_discovery_results", ["job_id"])
    op.create_index("ix_contact_discovery_results_company_id", "contact_discovery_results", ["company_id"])

    op.create_table(
        "contact_discovery_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["contact_discovery_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_contact_discovery_logs_job_id", "contact_discovery_logs", ["job_id"])


def downgrade() -> None:
    op.drop_index("ix_contact_discovery_logs_job_id", table_name="contact_discovery_logs")
    op.drop_table("contact_discovery_logs")
    op.drop_index("ix_contact_discovery_results_company_id", table_name="contact_discovery_results")
    op.drop_index("ix_contact_discovery_results_job_id", table_name="contact_discovery_results")
    op.drop_table("contact_discovery_results")
    op.drop_table("contact_discovery_jobs")
    op.drop_index("ix_email_verification_history_email", table_name="email_verification_history")
    op.drop_table("email_verification_history")
    op.drop_index("ix_contact_emails_contact_id", table_name="contact_emails")
    op.drop_table("contact_emails")
    op.drop_index("ix_contacts_normalized_role", table_name="contacts")
    op.drop_column("contacts", "do_not_contact")
    op.drop_column("contacts", "manual_lock")
    op.drop_column("contacts", "priority_explanation")
    op.drop_column("contacts", "priority_score")
    op.drop_column("contacts", "normalized_role")

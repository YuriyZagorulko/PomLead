"""CRM identification status and email verification status.

Existing companies and projects become identification_status=anonymous.
That does not mean they were researched, and it does not confirm them.
A stored email becomes unknown. A missing email becomes not_found.
Neither value is valid. Additional addresses stored as plain strings gain
status unknown beside the address. Downgrade drops those statuses.

Revision ID: 017_crm_identification
Revises: 016_crm_foundation
"""

from __future__ import annotations

import json

import sqlalchemy as sa
from alembic import op

revision = "017_crm_identification"
down_revision = "016_crm_foundation"
branch_labels = None
depends_on = None

IDENTIFICATION = "identification_status IN ('confirmed', 'probable', 'anonymous', 'not_a_client')"
EMAIL_STATUS = "{column} IN ('valid', 'invalid', 'catch_all', 'unknown', 'not_found')"


def _attach_status(raw: str | None) -> str | None:
    if not raw:
        return raw
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    if not isinstance(data, list):
        return raw
    changed = False
    converted = []
    for item in data:
        if isinstance(item, str) and item.strip():
            converted.append({"email": item.strip(), "status": "unknown"})
            changed = True
        elif isinstance(item, dict) and item.get("email"):
            converted.append({"email": str(item["email"]).strip(), "status": item.get("status") or "unknown"})
        else:
            converted.append(item)
    if not changed:
        return raw
    return json.dumps(converted, ensure_ascii=False)


def _strip_status(raw: str | None) -> str | None:
    if not raw:
        return raw
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    if not isinstance(data, list):
        return raw
    plain = []
    for item in data:
        if isinstance(item, dict) and item.get("email"):
            plain.append(str(item["email"]).strip())
        elif isinstance(item, str):
            plain.append(item)
    return json.dumps(plain, ensure_ascii=False)


def _rewrite_additional(table: str, restore_plain: bool) -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text(f"SELECT id, additional_emails_json FROM {table} WHERE additional_emails_json IS NOT NULL")).fetchall()
    for row in rows:
        updated = _strip_status(row.additional_emails_json) if restore_plain else _attach_status(row.additional_emails_json)
        if updated != row.additional_emails_json:
            bind.execute(
                sa.text(f"UPDATE {table} SET additional_emails_json = :value WHERE id = :id"),
                {"value": updated, "id": row.id},
            )


def upgrade() -> None:
    op.add_column(
        "crm_companies",
        sa.Column("identification_status", sa.String(length=32), server_default=sa.text("'anonymous'"), nullable=False),
    )
    op.add_column(
        "crm_projects",
        sa.Column("identification_status", sa.String(length=32), server_default=sa.text("'anonymous'"), nullable=False),
    )
    op.add_column(
        "crm_companies",
        sa.Column("general_email_status", sa.String(length=32), server_default=sa.text("'not_found'"), nullable=False),
    )
    op.add_column(
        "crm_people",
        sa.Column("primary_email_status", sa.String(length=32), server_default=sa.text("'not_found'"), nullable=False),
    )
    op.execute(
        "UPDATE crm_companies SET general_email_status = 'unknown' "
        "WHERE general_email IS NOT NULL AND btrim(general_email) <> ''"
    )
    op.execute(
        "UPDATE crm_people SET primary_email_status = 'unknown' "
        "WHERE primary_email IS NOT NULL AND btrim(primary_email) <> ''"
    )
    _rewrite_additional("crm_companies", restore_plain=False)
    _rewrite_additional("crm_people", restore_plain=False)
    op.create_index("ix_crm_companies_identification_status", "crm_companies", ["identification_status"])
    op.create_index("ix_crm_projects_identification_status", "crm_projects", ["identification_status"])
    op.create_check_constraint("ck_crm_companies_identification_status", "crm_companies", IDENTIFICATION)
    op.create_check_constraint("ck_crm_projects_identification_status", "crm_projects", IDENTIFICATION)
    op.create_check_constraint(
        "ck_crm_companies_general_email_status", "crm_companies", EMAIL_STATUS.format(column="general_email_status")
    )
    op.create_check_constraint(
        "ck_crm_people_primary_email_status", "crm_people", EMAIL_STATUS.format(column="primary_email_status")
    )


def downgrade() -> None:
    _rewrite_additional("crm_companies", restore_plain=True)
    _rewrite_additional("crm_people", restore_plain=True)
    op.drop_constraint("ck_crm_people_primary_email_status", "crm_people", type_="check")
    op.drop_constraint("ck_crm_companies_general_email_status", "crm_companies", type_="check")
    op.drop_constraint("ck_crm_projects_identification_status", "crm_projects", type_="check")
    op.drop_constraint("ck_crm_companies_identification_status", "crm_companies", type_="check")
    op.drop_index("ix_crm_projects_identification_status", table_name="crm_projects")
    op.drop_index("ix_crm_companies_identification_status", table_name="crm_companies")
    op.drop_column("crm_people", "primary_email_status")
    op.drop_column("crm_companies", "general_email_status")
    op.drop_column("crm_projects", "identification_status")
    op.drop_column("crm_companies", "identification_status")

"""Partner agencies: partnership interest per agency, lead format per message.

Adds partner_agencies.partnership_interest (JSON list, default []) and partnership_notes,
partner_outreach_messages.offer_emphasis, and the "partnership_change" activity type.
Downgrade drops the columns; it fails while "partnership_change" activities exist
(delete them first: they cannot satisfy the old type constraint).

Revision ID: 025_partner_partnership_models
Revises: 024_partner_message_agent_model
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "025_partner_partnership_models"
down_revision = "024_partner_message_agent_model"
branch_labels = None
depends_on = None

# Frozen copies: the app enums may change later.
_OLD_ACTIVITY_TYPES = (
    "note", "stage_change", "email_sent", "email_reply", "email_bounce",
    "linkedin_request_sent", "linkedin_message_sent", "call_booked", "call_done",
)
_NEW_ACTIVITY_TYPES = (*_OLD_ACTIVITY_TYPES, "partnership_change")
_CK = "ck_partner_agency_activities_type"


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    with op.batch_alter_table("partner_agencies") as batch:
        batch.add_column(sa.Column("partnership_interest", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
        batch.add_column(sa.Column("partnership_notes", sa.Text(), nullable=True))
    with op.batch_alter_table("partner_outreach_messages") as batch:
        batch.add_column(sa.Column("offer_emphasis", sa.String(length=32), nullable=True))
    with op.batch_alter_table("partner_agency_activities") as batch:
        batch.drop_constraint(_CK, type_="check")
        batch.create_check_constraint(_CK, _in("type", _NEW_ACTIVITY_TYPES))


def downgrade() -> None:
    with op.batch_alter_table("partner_agency_activities") as batch:
        batch.drop_constraint(_CK, type_="check")
        batch.create_check_constraint(_CK, _in("type", _OLD_ACTIVITY_TYPES))
    with op.batch_alter_table("partner_outreach_messages") as batch:
        batch.drop_column("offer_emphasis")
    with op.batch_alter_table("partner_agencies") as batch:
        batch.drop_column("partnership_notes")
        batch.drop_column("partnership_interest")

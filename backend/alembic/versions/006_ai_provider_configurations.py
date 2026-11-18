"""Stage 4.1 multi-configuration AI provider manager

Revision ID: 006_ai_provider_configurations
Revises: 005_ai_provider_settings
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006_ai_provider_configurations"
down_revision: Union[str, None] = "005_ai_provider_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_provider_configurations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("provider_type", sa.String(length=32), nullable=False),
        sa.Column("encrypted_secrets", sa.Text(), nullable=True),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("last_test_status", sa.String(length=32), nullable=True),
        sa.Column("last_test_message", sa.Text(), nullable=True),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_provider_configurations_provider_type", "ai_provider_configurations", ["provider_type"])

    conn = op.get_bind()
    legacy = conn.execute(
        sa.text(
            "SELECT id, provider, enabled, config_json, encrypted_secrets, "
            "last_test_status, last_test_message, last_tested_at "
            "FROM ai_provider_settings"
        )
    ).fetchall()

    active_id = None
    for row in legacy:
        provider = row[1]
        name = {"openai": "OpenAI", "openrouter": "OpenRouter"}.get(provider, provider.title())
        if row[3] or row[4]:
            result = conn.execute(
                sa.text(
                    "INSERT INTO ai_provider_configurations "
                    "(name, provider_type, encrypted_secrets, config_json, enabled, "
                    "last_test_status, last_test_message, last_tested_at) "
                    "VALUES (:name, :ptype, :secrets, :config, :enabled, :status, :msg, :tested_at) "
                    "RETURNING id"
                ),
                {
                    "name": name,
                    "ptype": provider,
                    "secrets": row[4],
                    "config": row[3],
                    "enabled": bool(row[2]),
                    "status": row[5],
                    "msg": row[6],
                    "tested_at": row[7],
                },
            )
            new_id = result.scalar()
            if row[2] and active_id is None:
                active_id = new_id

    op.drop_index("ix_ai_provider_settings_provider", table_name="ai_provider_settings")
    op.drop_table("ai_provider_settings")

    op.create_table(
        "ai_provider_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "active_configuration_id",
            sa.Integer(),
            sa.ForeignKey("ai_provider_configurations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("active_configuration_id", name="uq_ai_provider_settings_active_configuration_id"),
    )
    conn.execute(sa.text("INSERT INTO ai_provider_settings (active_configuration_id) VALUES (:aid)"), {"aid": active_id})


def downgrade() -> None:
    conn = op.get_bind()
    op.drop_table("ai_provider_settings")

    op.create_table(
        "ai_provider_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("encrypted_secrets", sa.Text(), nullable=True),
        sa.Column("last_test_status", sa.String(length=32), nullable=True),
        sa.Column("last_test_message", sa.Text(), nullable=True),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", name="uq_ai_provider_settings_provider"),
    )
    op.create_index("ix_ai_provider_settings_provider", "ai_provider_settings", ["provider"], unique=True)

    configs = conn.execute(
        sa.text(
            "SELECT name, provider_type, encrypted_secrets, config_json, enabled, "
            "last_test_status, last_test_message, last_tested_at FROM ai_provider_configurations"
        )
    ).fetchall()
    seen_providers = set()
    for c in configs:
        ptype = c[1]
        if ptype in seen_providers:
            continue
        seen_providers.add(ptype)
        conn.execute(
            sa.text(
                "INSERT INTO ai_provider_settings "
                "(provider, enabled, config_json, encrypted_secrets, last_test_status, "
                "last_test_message, last_tested_at) "
                "VALUES (:provider, :enabled, :config, :secrets, :status, :msg, :tested_at)"
            ),
            {
                "provider": ptype,
                "enabled": c[4],
                "config": c[3],
                "secrets": c[2],
                "status": c[5],
                "msg": c[6],
                "tested_at": c[7],
            },
        )

    op.drop_index("ix_ai_provider_configurations_provider_type", table_name="ai_provider_configurations")
    op.drop_table("ai_provider_configurations")

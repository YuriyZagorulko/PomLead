from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin


class AIProviderConfiguration(Base, TimestampMixin):
    __tablename__ = "ai_provider_configurations"
    __table_args__ = (Index("ix_ai_provider_configurations_provider_type", "provider_type"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128))
    provider_type: Mapped[str] = mapped_column(String(32))
    encrypted_secrets: Mapped[str | None] = mapped_column(Text, nullable=True)
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_test_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_test_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIProviderSetting(Base, TimestampMixin):
    """Singleton row storing the globally active AI provider configuration reference."""

    __tablename__ = "ai_provider_settings"
    __table_args__ = (
        UniqueConstraint("active_configuration_id", name="uq_ai_provider_settings_active_configuration_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    active_configuration_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_provider_configurations.id", ondelete="SET NULL"),
        nullable=True,
    )

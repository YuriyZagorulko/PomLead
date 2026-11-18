from __future__ import annotations

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class LeadSearchProfile(Base, TimestampMixin):
    __tablename__ = "lead_search_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    jobs: Mapped[list["DiscoveryJob"]] = relationship(back_populates="lead_search_profile")

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.enums import IntegrationKind


class IntegrationConfigUpdate(BaseModel):
    enabled: bool | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, str] = Field(default_factory=dict)


class IntegrationPublic(BaseModel):
    kind: IntegrationKind
    label: str
    enabled: bool
    config: dict[str, Any]
    secret_fields: list[str]
    masked_secrets: dict[str, str | None]
    has_secrets: bool
    last_test_status: str | None
    last_test_message: str | None
    last_tested_at: datetime | None
    provider_capabilities: dict[str, bool] | None = None
    usage_hint: dict[str, Any] | None = None


class IntegrationTestResult(BaseModel):
    ok: bool
    message: str

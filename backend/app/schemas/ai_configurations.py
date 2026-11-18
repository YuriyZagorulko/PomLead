from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.ai_enums import AIProviderKind, AIProviderRuntime


class AIModelOption(BaseModel):
    id: str
    name: str


class ProviderCatalogItem(BaseModel):
    provider_type: AIProviderKind
    label: str
    description: str
    runtime: AIProviderRuntime
    supports_live_models: bool = True
    test_warning: str | None = None


class AIConfigurationPublic(BaseModel):
    id: int
    name: str
    provider_type: AIProviderKind
    provider_label: str
    runtime: AIProviderRuntime
    model_id: str | None = None
    custom_model_id: str | None = None
    use_custom_model: bool = False
    effective_model: str | None = None
    masked_api_key: str | None = None
    has_api_key: bool
    enabled: bool
    is_active: bool
    connection_status: str
    last_test_status: str | None
    last_test_message: str | None
    last_tested_at: datetime | None
    mock_mode: bool = False


class AIConfigurationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    provider_type: AIProviderKind
    model_id: str | None = None
    custom_model_id: str | None = None
    use_custom_model: bool = False
    api_key: str | None = None


class AIConfigurationUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    model_id: str | None = None
    custom_model_id: str | None = None
    use_custom_model: bool | None = None
    enabled: bool | None = None
    api_key: str | None = None


class AIConfigurationTestResult(BaseModel):
    ok: bool
    message: str
    mock: bool = False
    connection_status: str


class AIModelListResponse(BaseModel):
    configuration_id: int
    models: list[AIModelOption]
    source: str
    error_code: str | None = None
    message: str | None = None


class AIActiveConfigurationResponse(BaseModel):
    active: AIConfigurationPublic | None

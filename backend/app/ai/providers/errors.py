from __future__ import annotations

import httpx

from app.ai.providers.base import AIConnectionTestResult


class AIProviderError(Exception):
    def __init__(self, error_type: str, message: str, status_code: int | None = None) -> None:
        self.error_type = error_type
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def classify_ai_http_error(exc: httpx.HTTPStatusError) -> AIProviderError:
    code = exc.response.status_code
    if code in (401, 403):
        return AIProviderError("authentication", "Invalid API credentials", code)
    if code == 402:
        return AIProviderError("quota", "Insufficient quota or billing issue", code)
    if code == 429:
        return AIProviderError("rate_limit", "Rate limit exceeded", code)
    if code >= 500:
        return AIProviderError("provider_outage", "Provider service unavailable", code)
    return AIProviderError("invalid_request", f"Request failed with status {code}", code)


def classify_ai_request_error(exc: httpx.RequestError) -> AIProviderError:
    if isinstance(exc, httpx.TimeoutException):
        return AIProviderError("timeout", "Connection timed out")
    return AIProviderError("network", "Network error reaching provider")

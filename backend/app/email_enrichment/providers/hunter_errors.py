from __future__ import annotations

import httpx


class HunterApiError(Exception):
    def __init__(self, error_type: str, message: str, status_code: int | None = None) -> None:
        self.error_type = error_type
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def classify_hunter_error(exc: Exception) -> HunterApiError:
    if isinstance(exc, HunterApiError):
        return exc
    if isinstance(exc, httpx.TimeoutException):
        return HunterApiError("timeout", "Hunter API request timed out")
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        body = exc.response.text[:500]
        if code == 401:
            return HunterApiError("authentication", "Invalid Hunter API key", code)
        if code == 402:
            return HunterApiError("insufficient_credits", "Insufficient Hunter credits", code)
        if code == 429:
            return HunterApiError("rate_limit", "Hunter rate limit exceeded", code)
        if code == 422:
            return HunterApiError("invalid_parameters", body or "Invalid parameters", code)
        if code >= 500:
            return HunterApiError("provider_error", f"Hunter server error {code}", code)
        return HunterApiError("http_error", body or f"HTTP {code}", code)
    return HunterApiError("unknown", str(exc))

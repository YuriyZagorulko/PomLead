from __future__ import annotations

import httpx

from app.people_search.base import PeopleDataProvider


class ProviderHttpError(Exception):
    def __init__(self, code: str, message: str, http_status: int | None = None) -> None:
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(message)


def classify_http_error(exc: httpx.HTTPStatusError) -> ProviderHttpError:
    code = exc.response.status_code
    body = exc.response.text[:500]
    if code == 401:
        return ProviderHttpError("authentication", "Invalid API credentials", code)
    if code == 402:
        return ProviderHttpError("insufficient_credits", "Insufficient credits", code)
    if code == 403:
        return ProviderHttpError("forbidden", "API access forbidden for this account", code)
    if code == 429:
        return ProviderHttpError("rate_limit", "Rate limit exceeded", code)
    if code >= 500:
        return ProviderHttpError("provider_error", f"Provider error {code}", code)
    return ProviderHttpError("http_error", body or f"HTTP {code}", code)


def request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict | None = None,
    json_body: dict | None = None,
    timeout: float = 45.0,
) -> dict:
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.request(method, url, headers=headers, params=params, json=json_body)
            if resp.status_code == 429:
                raise ProviderHttpError("rate_limit", "Rate limit exceeded", 429)
            if resp.status_code == 401:
                raise ProviderHttpError("authentication", "Invalid API credentials", 401)
            if resp.status_code == 402:
                raise ProviderHttpError("insufficient_credits", "Insufficient credits", 402)
            if resp.status_code == 403:
                raise ProviderHttpError("forbidden", body_text(resp), 403)
            if resp.status_code == 404:
                raise ProviderHttpError("not_found", body_text(resp) or "Endpoint not found", 404)
            resp.raise_for_status()
            if not resp.content:
                return {}
            return resp.json()
    except ProviderHttpError:
        raise
    except httpx.HTTPStatusError as exc:
        raise classify_http_error(exc) from exc
    except httpx.TimeoutException as exc:
        raise ProviderHttpError("timeout", "Request timed out") from exc


def body_text(resp: httpx.Response) -> str:
    return (resp.text or "")[:500]


def provider_result_from_error(provider: PeopleDataProvider, exc: Exception) -> dict:
    if isinstance(exc, ProviderHttpError):
        return {"ok": False, "error_code": exc.code, "message": exc.message}
    return {"ok": False, "error_code": "unknown", "message": str(exc)}

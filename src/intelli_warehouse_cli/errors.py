"""Stable API errors and CLI exit-code mapping."""

from __future__ import annotations

from enum import IntEnum
from typing import Any

import httpx


class ExitCode(IntEnum):
    OK = 0
    USAGE = 2
    AUTHENTICATION = 3
    GOVERNANCE = 4
    QUERY = 5
    NETWORK = 6
    FILE = 7
    CANCELLED = 130


class ApiError(Exception):
    def __init__(
        self,
        *,
        status: int,
        code: str,
        detail: str,
        request_id: str | None,
        retryable: bool,
        title: str = "Request failed",
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.request_id = request_id
        self.retryable = retryable
        self.title = title


class StreamProtocolError(Exception):
    """Raised when an NDJSON stream is malformed or lacks a terminal record."""

    def __init__(self, detail: str, *, code: str = "stream_incomplete") -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


_AUTH_CODES = {
    "authentication_required",
    "missing_bearer_token",
    "invalid_api_key",
    "api_key_disabled",
    "api_key_expired",
    "api_key_revoked",
    "not_authenticated",
}
_GOVERNANCE_CODES = {
    "forbidden",
    "table_not_allowed",
    "table_not_in_user_permission",
    "table_not_in_allowlist",
    "sql_not_readonly",
    "sql_multiple_statements",
    "sql_parse_failed",
    "column_not_allowed",
    "column_star_positional_not_allowed",
}


def raise_for_status(response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    payload: dict[str, Any] = {}
    try:
        raw: Any = response.json()
        if isinstance(raw, dict):
            payload = raw
    except ValueError:
        pass
    code = str(payload.get("code") or _status_code(response.status_code))
    raise ApiError(
        status=response.status_code,
        code=code,
        detail=str(payload.get("detail") or response.reason_phrase or "Request failed"),
        request_id=_optional_text(payload.get("request_id")),
        retryable=bool(payload.get("retryable", response.status_code in {429, 502, 503, 504})),
        title=str(payload.get("title") or "Request failed"),
    )


def exit_code_for(error: BaseException) -> int:
    if isinstance(error, ApiError):
        if error.code in _AUTH_CODES or error.status == 401:
            return ExitCode.AUTHENTICATION
        if error.code in _GOVERNANCE_CODES or error.status == 403:
            return ExitCode.GOVERNANCE
        if error.code == "query_cancelled":
            return ExitCode.CANCELLED
        if error.retryable or error.status in {429, 502, 503, 504}:
            return ExitCode.NETWORK
        return ExitCode.QUERY
    if isinstance(error, StreamProtocolError):
        return ExitCode.QUERY
    if isinstance(error, (httpx.TransportError, TimeoutError, ConnectionError)):
        return ExitCode.NETWORK
    return ExitCode.USAGE


def _status_code(status: int) -> str:
    return {
        400: "invalid_request",
        401: "authentication_required",
        403: "forbidden",
        422: "invalid_request",
        429: "concurrency_exceeded",
        503: "service_unavailable",
    }.get(status, "request_failed")


def _optional_text(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)

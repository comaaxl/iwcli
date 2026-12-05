"""Explicit bounded retry for non-streaming operations."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

import httpx

from intelli_warehouse_cli.errors import ApiError

MAX_RETRIES = 5
T = TypeVar("T")

_NON_RETRYABLE_CODES = {
    "authentication_required",
    "missing_bearer_token",
    "invalid_api_key",
    "api_key_disabled",
    "api_key_expired",
    "api_key_revoked",
    "not_authenticated",
    "forbidden",
    "table_not_allowed",
    "table_not_in_user_permission",
    "table_not_in_allowlist",
    "sql_not_readonly",
    "sql_multiple_statements",
    "sql_parse_failed",
}


def run_with_retries(
    operation: Callable[[], T],
    *,
    retries: int,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    if retries < 0 or retries > MAX_RETRIES:
        raise ValueError(f"retries must be between 0 and {MAX_RETRIES}")
    attempt = 0
    while True:
        try:
            return operation()
        except BaseException as error:
            if attempt >= retries or not _is_retryable(error):
                raise
            delay = min(0.25 * (2**attempt), 2.0)
            sleep(delay)
            attempt += 1


def _is_retryable(error: BaseException) -> bool:
    if isinstance(error, ApiError):
        if error.code in _NON_RETRYABLE_CODES or error.status in {401, 403}:
            return False
        return error.retryable or error.status in {429, 502, 503, 504}
    return isinstance(error, (httpx.TransportError, TimeoutError, ConnectionError))

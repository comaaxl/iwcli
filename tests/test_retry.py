from __future__ import annotations

import httpx
import pytest

from intelli_warehouse_cli.errors import ApiError
from intelli_warehouse_cli.retry import run_with_retries


def test_no_retry_by_default() -> None:
    calls = 0

    def operation() -> None:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("connection refused")

    with pytest.raises(httpx.ConnectError):
        run_with_retries(operation, retries=0)

    assert calls == 1


def test_transient_failure_is_retried_then_succeeds() -> None:
    calls = 0

    def operation() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ApiError(
                status=503,
                code="service_unavailable",
                detail="try again",
                request_id="req-1",
                retryable=True,
            )
        return "ok"

    assert run_with_retries(operation, retries=2, sleep=lambda _: None) == "ok"
    assert calls == 2


@pytest.mark.parametrize(
    "error",
    [
        ApiError(
            status=400,
            code="sql_not_readonly",
            detail="readonly required",
            request_id="req-1",
            retryable=False,
        ),
        ApiError(
            status=401,
            code="invalid_api_key",
            detail="invalid key",
            request_id="req-2",
            retryable=True,
        ),
    ],
)
def test_auth_and_governance_errors_are_never_retried(error: ApiError) -> None:
    calls = 0

    def operation() -> None:
        nonlocal calls
        calls += 1
        raise error

    with pytest.raises(ApiError):
        run_with_retries(operation, retries=5, sleep=lambda _: None)

    assert calls == 1

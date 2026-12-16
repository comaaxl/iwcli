from __future__ import annotations

import httpx
import pytest

from intelli_warehouse_cli.client import WarehouseClient
from intelli_warehouse_cli.errors import ApiError, exit_code_for


def test_client_converts_problem_response_to_stable_auth_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            headers={"Content-Type": "application/problem+json"},
            json={
                "type": "urn:warehouse-mcp:error:invalid_api_key",
                "title": "Authentication required",
                "status": 401,
                "detail": "Invalid API key",
                "code": "invalid_api_key",
                "request_id": "req-auth-1",
                "retryable": False,
            },
        )

    client = WarehouseClient(
        base_url="http://warehouse.test",
        api_key="bad-key",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as captured:
        client.tables()

    error = captured.value
    assert error.code == "invalid_api_key"
    assert error.request_id == "req-auth-1"
    assert exit_code_for(error) == 3


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            ApiError(
                status=400,
                code="sql_not_readonly",
                detail="readonly required",
                request_id="req-1",
                retryable=False,
            ),
            4,
        ),
        (
            ApiError(
                status=400,
                code="column_not_allowed",
                detail="Query references columns that do not exist or are not authorized",
                request_id="req-col-1",
                retryable=False,
            ),
            4,
        ),
        (
            ApiError(
                status=400,
                code="column_star_positional_not_allowed",
                detail="Queries with SELECT * on restricted tables must use explicit column names",
                request_id="req-col-2",
                retryable=False,
            ),
            4,
        ),
        (
            ApiError(
                status=503,
                code="service_unavailable",
                detail="try again",
                request_id="req-2",
                retryable=True,
            ),
            6,
        ),
        (
            ApiError(
                status=400,
                code="invalid_query",
                detail="invalid sql",
                request_id="req-3",
                retryable=False,
            ),
            5,
        ),
        (httpx.ConnectError("connection refused"), 6),
    ],
)
def test_exit_code_mapping_is_stable(error: BaseException, expected: int) -> None:
    assert exit_code_for(error) == expected

from __future__ import annotations

import gzip
import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from intelli_warehouse_cli.client import (
    WarehouseClient,
    default_download_timeout,
    default_request_timeout,
    detect_client_platform,
)
from intelli_warehouse_cli.errors import ApiError, StreamProtocolError
from intelli_warehouse_cli.version import __version__


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> WarehouseClient:
    return WarehouseClient(
        base_url="http://warehouse.test",
        api_key="api-key-1",
        client_name="iwcli",
        client_version="0.1.0",
        client_platform="macos-arm64",
        transport=httpx.MockTransport(handler),
    )


def test_client_fetches_tables_with_bearer_and_client_headers() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url == httpx.URL("http://warehouse.test/api/v1/tables")
        assert request.headers["authorization"] == "Bearer api-key-1"
        assert request.headers["x-warehouse-client-name"] == "iwcli"
        assert request.headers["x-warehouse-client-version"] == "0.1.0"
        assert request.headers["x-warehouse-client-platform"] == "macos-arm64"
        return httpx.Response(200, json={"tables": [{"schema": "dwa", "table_name": "orders"}]})

    tables = _client(handler).tables()

    assert tables == [{"schema": "dwa", "table_name": "orders"}]


def test_default_request_timeout_uses_expected_components(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WAREHOUSE_CLI_TIMEOUT", raising=False)

    timeout = default_request_timeout()

    assert timeout.connect == 10.0
    assert timeout.read == 300.0
    assert timeout.write == 60.0
    assert timeout.pool == 10.0


def test_default_download_timeout_uses_expected_components(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WAREHOUSE_CLI_DOWNLOAD_TIMEOUT", raising=False)

    timeout = default_download_timeout()

    assert timeout.connect == 10.0
    assert timeout.read == 1200.0
    assert timeout.write == 60.0
    assert timeout.pool == 10.0


def test_timeout_read_values_can_be_overridden_by_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WAREHOUSE_CLI_TIMEOUT", "600")
    monkeypatch.setenv("WAREHOUSE_CLI_DOWNLOAD_TIMEOUT", "900")

    assert default_request_timeout().read == 600.0
    assert default_download_timeout().read == 900.0


def test_client_fetches_columns_for_qualified_table() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url == httpx.URL("http://warehouse.test/api/v1/tables/dwa.orders/columns")
        return httpx.Response(
            200,
            json={"table": "dwa.orders", "columns": [{"column_name": "order_id", "data_type": "bigint"}]},
        )

    columns = _client(handler).columns("dwa.orders")

    assert columns == [{"column_name": "order_id", "data_type": "bigint"}]


def test_client_runs_compact_query_with_typed_vars_and_query_id() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url == httpx.URL("http://warehouse.test/api/v1/query")
        assert json.loads(request.content) == {
            "sql": "SELECT * FROM hr.employees WHERE active = ${active}",
            "vars": {"active": True},
            "query_id": "q-1",
        }
        return httpx.Response(
            200,
            json={
                "columns": ["employee_no"],
                "column_types": ["text"],
                "rows": [["E001"]],
                "row_count": 1,
                "max_rows": 100,
                "truncated": False,
            },
        )

    result = _client(handler).query(
        "SELECT * FROM hr.employees WHERE active = ${active}",
        vars={"active": True},
        query_id="q-1",
    )

    assert result["rows"] == [["E001"]]


def test_client_parses_query_stream_ndjson_records() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url == httpx.URL("http://warehouse.test/api/v1/query/stream")
        assert json.loads(request.content) == {
            "sql": "SELECT employee_no FROM hr.employees",
            "query_id": "q-stream-1",
        }
        return httpx.Response(
            200,
            headers={"Content-Type": "application/x-ndjson"},
            text=(
                '{"type":"meta","columns":["employee_no"],"column_types":["text"],"max_rows":100}\n'
                '["E001"]\n'
                '{"type":"end","row_count":1,"truncated":false}\n'
            ),
        )

    records = list(
        _client(handler).query_stream(
            "SELECT employee_no FROM hr.employees",
            query_id="q-stream-1",
        )
    )

    assert records == [
        {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100},
        ["E001"],
        {"type": "end", "row_count": 1, "truncated": False},
    ]


def test_client_parses_ndjson_with_unicode_line_separator_inside_value() -> None:
    value = "line\u0085line\u2028line\u2029line"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "application/x-ndjson"},
            text=(
                '{"type":"meta","columns":["value"],"column_types":["text"],"max_rows":100}\n'
                f'["{value}"]\n'
                '{"type":"end","row_count":1,"truncated":false}\n'
            ),
        )

    records = list(_client(handler).query_stream("SELECT value FROM hr.employees"))

    assert records == [
        {"type": "meta", "columns": ["value"], "column_types": ["text"], "max_rows": 100},
        [value],
        {"type": "end", "row_count": 1, "truncated": False},
    ]


def test_client_rejects_stream_without_terminal_record() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "application/x-ndjson"},
            text='{"type":"meta","columns":["employee_no"],"column_types":["text"],"max_rows":100}\n["E001"]\n',
        )

    with pytest.raises(StreamProtocolError, match="terminal"):
        list(_client(handler).query_stream("SELECT employee_no FROM hr.employees"))


def test_client_reads_stream_error_body_before_raising_api_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            headers={"Content-Type": "application/problem+json"},
            stream=httpx.ByteStream(
                b'{"type":"urn:warehouse-mcp:error:table_not_allowed","title":"Invalid query request",'
                b'"status":400,"detail":"Objects are not allowed: dwa.secret","code":"table_not_allowed",'
                b'"request_id":"req-1","retryable":false}'
            ),
        )

    with pytest.raises(ApiError) as exc_info:
        list(_client(handler).query_stream("SELECT * FROM dwa.secret"))

    assert exc_info.value.code == "table_not_allowed"
    assert exc_info.value.request_id == "req-1"


def test_client_rejects_terminal_error_stream() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "application/x-ndjson"},
            text=(
                '{"type":"meta","columns":["employee_no"],"column_types":["text"],"max_rows":100}\n'
                '{"type":"error","code":"stream_failed","detail":"boom","retryable":false}\n'
            ),
        )

    with pytest.raises(StreamProtocolError) as exc_info:
        list(_client(handler).query_stream("SELECT employee_no FROM hr.employees"))

    assert exc_info.value.code == "stream_failed"


def test_client_cancels_query_by_id() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url == httpx.URL("http://warehouse.test/api/v1/query/cancel")
        assert json.loads(request.content) == {"query_id": "q-cancel-1"}
        return httpx.Response(200, json={"cancelled": True})

    cancelled = _client(handler).cancel("q-cancel-1")

    assert cancelled is True


def test_client_creates_download_export() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url == httpx.URL("http://warehouse.test/api/v1/download")
        assert json.loads(request.content) == {
            "sql": "SELECT employee_no FROM hr.employees",
            "file_format": "csv",
            "vars": {"active": True},
        }
        return httpx.Response(
            200,
            json={
                "status": "ready",
                "download_url": "http://warehouse.test/portal/download/token-1",
                "row_count": 3,
                "format": "csv",
                "expires_in": 600,
            },
        )

    result = _client(handler).create_download(
        "SELECT employee_no FROM hr.employees",
        file_format="csv",
        vars={"active": True},
    )

    assert result["download_url"].endswith("/portal/download/token-1")


def test_client_downloads_export_file(tmp_path: Path) -> None:
    output = tmp_path / "result.csv"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url == httpx.URL("http://warehouse.test/portal/download/token-1")
        assert "authorization" not in request.headers
        return httpx.Response(200, content=b"employee_no\nE001\n")

    _client(handler).download_file(
        "http://warehouse.test/portal/download/token-1",
        output,
    )

    assert output.read_bytes() == b"employee_no\nE001\n"


def test_client_refuses_foreign_download_origin(tmp_path: Path) -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, content=b"secret")

    with pytest.raises(ValueError, match="configured Warehouse origin"):
        _client(handler).download_file("https://foreign.example/export", tmp_path / "result.csv")

    assert called is False


def test_client_streams_download_in_one_request_and_decodes_gzip(tmp_path: Path) -> None:
    output = tmp_path / "result.csv"
    compressed = gzip.compress(b"\xef\xbb\xbfemployee_no\nE001\n")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url == httpx.URL("http://warehouse.test/api/v1/download/stream")
        assert request.headers["authorization"] == "Bearer api-key-1"
        assert request.headers["x-warehouse-client-name"] == "iwcli"
        assert json.loads(request.content) == {
            "sql": "SELECT employee_no FROM hr.employees",
            "file_format": "csv",
            "vars": {"active": True},
        }
        return httpx.Response(
            200,
            headers={
                "Content-Type": "text/csv; charset=utf-8",
                "Content-Encoding": "gzip",
            },
            content=compressed,
        )

    _client(handler).download_stream(
        "SELECT employee_no FROM hr.employees",
        output,
        file_format="csv",
        vars={"active": True},
    )

    assert output.read_bytes() == b"\xef\xbb\xbfemployee_no\nE001\n"


def test_client_stream_download_surfaces_api_error(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            headers={"Content-Type": "application/problem+json"},
            json={
                "status": 400,
                "code": "column_not_allowed",
                "detail": "Query references unauthorized columns",
                "request_id": "req-download",
                "retryable": False,
            },
        )

    with pytest.raises(ApiError) as exc_info:
        _client(handler).download_stream("SELECT secret FROM hr.employees", tmp_path / "result.csv")

    assert exc_info.value.code == "column_not_allowed"
    assert exc_info.value.request_id == "req-download"


def test_client_defaults_audit_metadata_to_package_and_platform() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-warehouse-client-version"] == __version__
        assert request.headers["x-warehouse-client-platform"] == detect_client_platform()
        return httpx.Response(200, json={"tables": []})

    client = WarehouseClient(
        base_url="http://warehouse.test",
        api_key="api-key-1",
        transport=httpx.MockTransport(handler),
    )
    try:
        assert client.tables() == []
    finally:
        client.close()


def test_client_sends_operator_audit_headers() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-warehouse-operator-no"] == "E009"
        assert request.headers["x-warehouse-operator-name"] == "%E5%BC%A0%E4%B8%89"
        return httpx.Response(200, json={"tables": []})

    client = WarehouseClient(
        base_url="http://warehouse.test",
        api_key="api-key-1",
        operator_no="E009",
        operator_name="张三",
        transport=httpx.MockTransport(handler),
    )
    try:
        assert client.tables() == []
    finally:
        client.close()

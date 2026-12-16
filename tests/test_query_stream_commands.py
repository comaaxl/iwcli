from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import typer
from typer.testing import CliRunner

from intelli_warehouse_cli.app import create_app
from intelli_warehouse_cli.credentials import Credential
from intelli_warehouse_cli.errors import ApiError


class Store:
    def resolve(self) -> Credential:
        return Credential(api_key="key-1", source="keychain")

    def save(self, api_key: str) -> None:
        pass

    def delete(self) -> None:
        pass


class Client:
    def __init__(self, records: list[Any]) -> None:
        self.records = records
        self.stream_calls: list[dict[str, Any]] = []
        self.cancelled: list[str] = []

    def tables(self) -> list[dict[str, Any]]:
        return []

    def columns(self, table: str) -> list[dict[str, Any]]:
        return []

    def query(self, sql: str, *, vars: dict[str, Any] | None = None, query_id: str | None = None) -> dict[str, Any]:
        return {}

    def query_stream(
        self,
        sql: str,
        *,
        vars: dict[str, Any] | None = None,
        query_id: str | None = None,
    ) -> Iterator[Any]:
        self.stream_calls.append({"sql": sql, "vars": vars, "query_id": query_id})
        yield from self.records

    def cancel(self, query_id: str) -> bool:
        self.cancelled.append(query_id)
        return True

    def create_download(
        self,
        sql: str,
        *,
        file_format: str = "csv",
        vars: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {}

    def download_file(self, url: str, output_path: Path) -> None:
        pass

    def close(self) -> None:
        pass


def _app(client: Client, *, query_id_factory: Callable[[], str] | None = None) -> typer.Typer:
    return create_app(
        client_factory=lambda profile, api_key, proxy, no_proxy: client,
        credential_store_factory=lambda profile: Store(),
        query_id_factory=query_id_factory,
    )


def test_query_stream_writes_ndjson_records_to_stdout() -> None:
    client = Client(
        [
            {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100},
            ["E001"],
            {"type": "end", "row_count": 1, "truncated": False},
        ]
    )

    result = CliRunner().invoke(
        _app(client),
        ["query", "stream", "--sql", "SELECT employee_no FROM hr.employees"],
    )

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.output.splitlines()]
    assert records == client.records


def test_query_stream_writes_ndjson_to_output_file(tmp_path: Path) -> None:
    output = tmp_path / "result.ndjson"
    client = Client(
        [
            {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100},
            ["E001"],
            {"type": "end", "row_count": 1, "truncated": False},
        ]
    )

    result = CliRunner().invoke(
        _app(client),
        [
            "query",
            "stream",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0
    assert [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()] == client.records


def test_query_stream_cancels_on_ctrl_c() -> None:
    class InterruptingClient(Client):
        def query_stream(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> Iterator[Any]:
            self.stream_calls.append({"sql": sql, "vars": vars, "query_id": query_id})
            yield {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100}
            raise KeyboardInterrupt

    client = InterruptingClient([])
    result = CliRunner().invoke(
        _app(client, query_id_factory=lambda: "q-stream-generated"),
        ["query", "stream", "--sql", "SELECT employee_no FROM hr.employees"],
    )

    assert result.exit_code == 130
    assert client.cancelled == ["q-stream-generated"]


def test_query_stream_refuses_existing_output_without_force(tmp_path: Path) -> None:
    output = tmp_path / "result.ndjson"
    output.write_text("old", encoding="utf-8")
    client = Client([])

    result = CliRunner().invoke(
        _app(client),
        [
            "query",
            "stream",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 7
    assert output.read_text(encoding="utf-8") == "old"


def test_query_stream_missing_end_does_not_publish_output(tmp_path: Path) -> None:
    output = tmp_path / "result.ndjson"
    client = Client(
        [
            {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100},
            ["E001"],
        ]
    )

    result = CliRunner().invoke(
        _app(client),
        [
            "query",
            "stream",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 5
    assert output.exists() is False


def test_query_stream_terminal_error_does_not_publish_output(tmp_path: Path) -> None:
    output = tmp_path / "result.ndjson"
    client = Client(
        [
            {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100},
            {"type": "error", "code": "stream_failed", "detail": "boom", "retryable": False},
        ]
    )

    result = CliRunner().invoke(
        _app(client),
        [
            "query",
            "stream",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 5
    assert output.exists() is False


def test_query_stream_permission_error_uses_governance_exit_code() -> None:
    class DeniedClient(Client):
        def query_stream(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> Iterator[Any]:
            raise ApiError(
                status=400,
                code="table_not_allowed",
                detail="Objects are not allowed: dwa.secret",
                request_id="req-1",
                retryable=False,
            )
            yield  # pragma: no cover

    result = CliRunner().invoke(
        _app(DeniedClient([])),
        ["query", "stream", "--sql", "SELECT * FROM dwa.secret"],
    )

    assert result.exit_code == 4
    assert "table_not_allowed" in result.stderr
    assert "Traceback" not in result.stderr


def test_query_stream_column_permission_denial_uses_governance_exit_code() -> None:
    class DeniedClient(Client):
        def query_stream(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> Iterator[Any]:
            raise ApiError(
                status=400,
                code="column_not_allowed",
                detail="Query references columns that do not exist or are not authorized",
                request_id="req-stream-denied",
                retryable=False,
            )
            yield  # pragma: no cover

    result = CliRunner().invoke(
        _app(DeniedClient([])),
        ["query", "stream", "--sql", "SELECT secret FROM hr.employees"],
    )

    assert result.exit_code == 4
    assert "column_not_allowed" in result.stderr
    assert "secret" not in result.stderr

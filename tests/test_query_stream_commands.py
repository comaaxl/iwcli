from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import typer
from typer.testing import CliRunner

from intelli_warehouse_cli.app import create_app
from intelli_warehouse_cli.credentials import Credential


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

    def close(self) -> None:
        pass


def _app(client: Client) -> typer.Typer:
    return create_app(
        client_factory=lambda profile, api_key: client,
        credential_store_factory=lambda profile: Store(),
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

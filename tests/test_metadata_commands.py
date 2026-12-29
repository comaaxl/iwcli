from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import typer
from typer.testing import CliRunner

from intelli_warehouse_cli.app import create_app
from intelli_warehouse_cli.credentials import Credential
from intelli_warehouse_cli.profiles import ProfileError


class Store:
    def resolve(self) -> Credential:
        return Credential(api_key="key-1", source="keychain")

    def save(self, api_key: str) -> None:
        pass

    def delete(self) -> None:
        pass


class Client:
    def __init__(self) -> None:
        self.tables_calls = 0
        self.columns_calls: list[str] = []

    def tables(self) -> list[dict[str, Any]]:
        self.tables_calls += 1
        return [{"schema": "dwa", "table_name": "orders"}]

    def columns(self, table: str) -> list[dict[str, Any]]:
        self.columns_calls.append(table)
        return [{"column_name": "order_id", "data_type": "bigint"}]

    def query(
        self,
        sql: str,
        *,
        vars: dict[str, Any] | None = None,
        query_id: str | None = None,
    ) -> dict[str, Any]:
        return {}

    def query_stream(
        self,
        sql: str,
        *,
        vars: dict[str, Any] | None = None,
        query_id: str | None = None,
    ) -> Iterator[Any]:
        return iter(())

    def cancel(self, query_id: str) -> bool:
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


def _app(client: Client) -> typer.Typer:
    return create_app(
        client_factory=lambda *args: client,
        credential_store_factory=lambda profile: Store(),
    )


def test_tables_command_outputs_json() -> None:
    client = Client()

    result = CliRunner().invoke(_app(client), ["tables"])

    assert result.exit_code == 0
    assert json.loads(result.output) == [{"schema": "dwa", "table_name": "orders"}]
    assert client.tables_calls == 1


def test_tables_command_renders_human_friendly_table() -> None:
    client = Client()

    result = CliRunner().invoke(_app(client), ["tables", "--format", "table"])

    assert result.exit_code == 0
    assert "dwa" in result.output
    assert "orders" in result.output
    assert "Table" in result.output


def test_tables_command_writes_json_to_file(tmp_path) -> None:
    client = Client()
    output = tmp_path / "tables.json"

    result = CliRunner().invoke(_app(client), ["tables", "--format", "json", "--output", str(output)])

    assert result.exit_code == 0
    assert json.loads(output.read_text(encoding="utf-8")) == [{"schema": "dwa", "table_name": "orders"}]


def test_columns_command_passes_qualified_table() -> None:
    client = Client()

    result = CliRunner().invoke(_app(client), ["columns", "dwa.orders"])

    assert result.exit_code == 0
    assert json.loads(result.output) == [{"column_name": "order_id", "data_type": "bigint"}]
    assert client.columns_calls == ["dwa.orders"]


def test_columns_command_renders_human_friendly_table() -> None:
    client = Client()

    result = CliRunner().invoke(_app(client), ["columns", "dwa.orders", "--format", "table"])

    assert result.exit_code == 0
    assert "order_id" in result.output
    assert "bigint" in result.output
    assert "Column" in result.output


def test_columns_command_writes_json_to_file(tmp_path) -> None:
    client = Client()
    output = tmp_path / "columns.json"

    result = CliRunner().invoke(
        _app(client),
        ["columns", "dwa.orders", "--format", "json", "--output", str(output)],
    )

    assert result.exit_code == 0
    assert json.loads(output.read_text(encoding="utf-8")) == [{"column_name": "order_id", "data_type": "bigint"}]


def test_profile_error_maps_to_usage_exit_code() -> None:
    def fail_client(*args: object) -> Client:
        raise ProfileError("WAREHOUSE_BASE_URL is required")

    app = create_app(
        client_factory=fail_client,
        credential_store_factory=lambda profile: Store(),
    )

    result = CliRunner().invoke(app, ["tables"])

    assert result.exit_code == 2
    assert "WAREHOUSE_BASE_URL is required" in result.stderr


def test_proxy_options_are_passed_to_client_factory() -> None:
    captured: dict[str, object] = {}

    def capture_client(*args: object) -> Client:
        captured.update(proxy=args[2], no_proxy=args[3])
        return Client()

    app = create_app(
        client_factory=capture_client,
        credential_store_factory=lambda profile: Store(),
    )

    result = CliRunner().invoke(app, ["tables", "--proxy", "http://proxy.example.com:8080"])

    assert result.exit_code == 0
    assert captured == {"proxy": "http://proxy.example.com:8080", "no_proxy": False}


def test_operator_options_are_passed_to_client_factory() -> None:
    captured: dict[str, object] = {}

    def capture_client(*args: object) -> Client:
        captured.update(operator_no=args[4], operator_name=args[5])
        return Client()

    app = create_app(
        client_factory=capture_client,
        credential_store_factory=lambda profile: Store(),
    )

    result = CliRunner().invoke(
        app,
        ["tables", "--operator-no", "E009", "--operator-name", "张三"],
    )

    assert result.exit_code == 0
    assert captured == {"operator_no": "E009", "operator_name": "张三"}


def test_proxy_and_no_proxy_are_mutually_exclusive() -> None:
    app = create_app(
        client_factory=lambda *args: Client(),
        credential_store_factory=lambda profile: Store(),
    )

    result = CliRunner().invoke(
        app,
        ["tables", "--proxy", "http://proxy.example.com:8080", "--no-proxy"],
    )

    assert result.exit_code == 2
    assert "cannot be used together" in result.stderr

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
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
    def __init__(self) -> None:
        self.queries: list[dict[str, Any]] = []

    def tables(self) -> list[dict[str, Any]]:
        return []

    def columns(self, table: str) -> list[dict[str, Any]]:
        return []

    def query(self, sql: str, *, vars: dict[str, Any] | None = None, query_id: str | None = None) -> dict[str, Any]:
        self.queries.append({"sql": sql, "vars": vars, "query_id": query_id})
        return {
            "columns": ["employee_no"],
            "column_types": ["text"],
            "rows": [["E001"]],
            "row_count": 1,
            "max_rows": 100,
            "truncated": False,
        }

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


def _app(
    client: Client,
    *,
    stdout_is_tty: bool = False,
    query_id_factory: Callable[[], str] | None = None,
) -> typer.Typer:
    return create_app(
        client_factory=lambda profile, api_key, proxy, no_proxy: client,
        credential_store_factory=lambda profile: Store(),
        stdout_is_tty=lambda: stdout_is_tty,
        query_id_factory=query_id_factory,
    )


def test_query_run_accepts_inline_sql_and_emits_compact_json() -> None:
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        [
            "query",
            "run",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--format",
            "json",
        ],
    )

    assert result.exit_code == 0
    assert json.loads(result.output)["rows"] == [["E001"]]
    assert client.queries[0]["sql"] == "SELECT employee_no FROM hr.employees"


def test_query_run_accepts_sql_file_and_csv_output(tmp_path: Path) -> None:
    sql_file = tmp_path / "query.sql"
    sql_file.write_text("SELECT employee_no FROM hr.employees", encoding="utf-8")
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        ["query", "run", "--file", str(sql_file), "--format", "csv"],
    )

    assert result.exit_code == 0
    assert result.output == '"employee_no"\n"E001"\n'


def test_query_run_accepts_stdin_sql_and_typed_vars() -> None:
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        [
            "query",
            "run",
            "--stdin",
            "--format",
            "json",
            "--var",
            "active=true",
        ],
        input="SELECT * FROM hr.employees WHERE active = ${active}\n",
    )

    assert result.exit_code == 0
    assert client.queries[0]["sql"] == "SELECT * FROM hr.employees WHERE active = ${active}"
    assert client.queries[0]["vars"] == {"active": True}


def test_query_run_uses_ndjson_for_interactive_terminal() -> None:
    result = CliRunner().invoke(
        _app(Client(), stdout_is_tty=True),
        ["query", "run", "--sql", "SELECT employee_no FROM hr.employees"],
    )

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.output.splitlines()]
    assert records == [
        {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100},
        ["E001"],
        {"type": "end", "row_count": 1, "truncated": False},
    ]


def test_query_run_explicit_table_is_human_readable() -> None:
    result = CliRunner().invoke(
        _app(Client(), stdout_is_tty=True),
        ["query", "run", "--format", "table", "--sql", "SELECT employee_no FROM hr.employees"],
    )

    assert result.exit_code == 0
    assert "employee_no" in result.output
    assert "E001" in result.output
    assert "…" not in result.output
    assert "+" in result.output
    assert "|" in result.output


def test_query_run_uses_ndjson_when_redirected() -> None:
    result = CliRunner().invoke(
        _app(Client(), stdout_is_tty=False),
        ["query", "run", "--sql", "SELECT employee_no FROM hr.employees"],
    )

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.output.splitlines()]
    assert records == [
        {"type": "meta", "columns": ["employee_no"], "column_types": ["text"], "max_rows": 100},
        ["E001"],
        {"type": "end", "row_count": 1, "truncated": False},
    ]


def test_query_run_writes_api_errors_only_to_stderr() -> None:
    class FailingClient(Client):
        def query(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> dict[str, Any]:
            raise ApiError(
                status=400,
                code="sql_not_readonly",
                detail="Only readonly SQL is allowed",
                request_id="req-1",
                retryable=False,
            )

    result = CliRunner().invoke(
        _app(FailingClient()),
        ["query", "run", "--sql", "DELETE FROM hr.employees"],
    )

    assert result.exit_code == 4
    assert result.stdout == ""
    assert "sql_not_readonly" in result.stderr


def test_query_run_column_permission_denial_uses_governance_exit_code() -> None:
    class DeniedClient(Client):
        def query(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> dict[str, Any]:
            raise ApiError(
                status=400,
                code="column_not_allowed",
                detail="Query references columns that do not exist or are not authorized",
                request_id="req-col-denied",
                retryable=False,
            )

    result = CliRunner().invoke(
        _app(DeniedClient()),
        ["query", "run", "--sql", "SELECT secret FROM hr.employees"],
    )

    assert result.exit_code == 4
    assert result.stdout == ""
    assert "column_not_allowed" in result.stderr
    assert "secret" not in result.stderr


def test_query_run_cancels_generated_query_id_on_ctrl_c() -> None:
    class InterruptingClient(Client):
        def __init__(self) -> None:
            super().__init__()
            self.cancelled: list[str] = []

        def query(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> dict[str, Any]:
            self.queries.append({"sql": sql, "vars": vars, "query_id": query_id})
            raise KeyboardInterrupt

        def cancel(self, query_id: str) -> bool:
            self.cancelled.append(query_id)
            return True

    client = InterruptingClient()
    result = CliRunner().invoke(
        _app(client, query_id_factory=lambda: "q-generated"),
        ["query", "run", "--sql", "SELECT employee_no FROM hr.employees"],
    )

    assert result.exit_code == 130
    assert client.queries[0]["query_id"] == "q-generated"
    assert client.cancelled == ["q-generated"]


def test_query_run_refuses_existing_output_without_force(tmp_path: Path) -> None:
    output = tmp_path / "result.csv"
    output.write_text("old", encoding="utf-8")

    result = CliRunner().invoke(
        _app(Client()),
        [
            "query",
            "run",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--format",
            "csv",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 7
    assert output.read_text(encoding="utf-8") == "old"


def test_query_run_force_overwrites_output_atomically(tmp_path: Path) -> None:
    output = tmp_path / "result.csv"
    output.write_text("old", encoding="utf-8")

    result = CliRunner().invoke(
        _app(Client()),
        [
            "query",
            "run",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--format",
            "csv",
            "--output",
            str(output),
            "--force",
        ],
    )

    assert result.exit_code == 0
    assert output.read_bytes().startswith(b"\xef\xbb\xbf")
    assert output.read_text(encoding="utf-8") == '\ufeff"employee_no"\n"E001"\n'


def test_query_run_csv_quotes_numeric_looking_text_values(tmp_path: Path) -> None:
    class NumericClient(Client):
        def query(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> dict[str, Any]:
            return {
                "columns": ["cust_id", "product_id"],
                "column_types": ["numeric", "text"],
                "rows": [["272022120012520", "272022120012520"]],
                "row_count": 1,
                "max_rows": 100,
                "truncated": False,
            }

    output = tmp_path / "result.csv"
    result = CliRunner().invoke(
        _app(NumericClient()),
        [
            "query",
            "run",
            "--sql",
            "SELECT cust_id FROM hr.customers",
            "--format",
            "csv",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0
    assert output.read_bytes().startswith(b"\xef\xbb\xbf")
    assert output.read_text(encoding="utf-8") == '\ufeff"cust_id","product_id"\n"272022120012520","272022120012520"\n'


def test_query_run_retries_only_when_explicitly_requested() -> None:
    class FlakyClient(Client):
        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def query(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> dict[str, Any]:
            self.attempts += 1
            if self.attempts == 1:
                raise ApiError(
                    status=503,
                    code="service_unavailable",
                    detail="try again",
                    request_id="req-retry",
                    retryable=True,
                )
            return super().query(sql, vars=vars, query_id=query_id)

    client = FlakyClient()
    result = CliRunner().invoke(
        _app(client),
        ["query", "run", "--sql", "SELECT employee_no FROM hr.employees", "--retry", "1"],
    )

    assert result.exit_code == 0
    assert client.attempts == 2


def test_query_run_maps_transport_failure_to_network_exit_code() -> None:
    class OfflineClient(Client):
        def query(
            self,
            sql: str,
            *,
            vars: dict[str, Any] | None = None,
            query_id: str | None = None,
        ) -> dict[str, Any]:
            raise httpx.ConnectError("server unreachable")

    result = CliRunner().invoke(
        _app(OfflineClient()),
        ["query", "run", "--sql", "SELECT employee_no FROM hr.employees"],
    )

    assert result.exit_code == 6
    assert "network_error" in result.stderr


def test_query_run_rejects_invalid_format_before_executing_query() -> None:
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        ["query", "run", "--sql", "SELECT employee_no FROM hr.employees", "--format", "jsno"],
    )

    assert result.exit_code == 2
    assert client.queries == []

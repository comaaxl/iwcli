from __future__ import annotations

from collections.abc import Iterator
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
    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []
        self.downloaded: list[tuple[str, Path]] = []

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
        self.created.append({"sql": sql, "file_format": file_format, "vars": vars})
        return {
            "status": "ready",
            "download_url": "http://warehouse.test/portal/download/token-1",
            "row_count": 3,
            "format": file_format,
            "expires_in": 600,
        }

    def download_file(self, url: str, output_path: Path) -> None:
        self.downloaded.append((url, output_path))
        output_path.write_bytes(b"employee_no\nE001\n")

    def close(self) -> None:
        pass


def _app(client: Client) -> typer.Typer:
    return create_app(
        client_factory=lambda profile, api_key, proxy, no_proxy: client,
        credential_store_factory=lambda profile: Store(),
    )


def test_download_creates_export_then_writes_atomic_file(tmp_path: Path) -> None:
    output = tmp_path / "result.csv"
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        [
            "download",
            "--sql",
            "SELECT employee_no FROM hr.employees WHERE active = ${active}",
            "--format",
            "csv",
            "--output",
            str(output),
            "--var",
            "active=true",
        ],
    )

    assert result.exit_code == 0
    assert client.created == [
        {
            "sql": "SELECT employee_no FROM hr.employees WHERE active = ${active}",
            "file_format": "csv",
            "vars": {"active": True},
        }
    ]
    assert client.downloaded[0][0].endswith("/portal/download/token-1")
    assert client.downloaded[0][1] != output
    assert output.read_bytes() == b"employee_no\nE001\n"


def test_download_supports_ndjson_format(tmp_path: Path) -> None:
    output = tmp_path / "result.ndjson"
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        [
            "download",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--format",
            "ndjson",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0
    assert client.created == [
        {
            "sql": "SELECT employee_no FROM hr.employees",
            "file_format": "ndjson",
            "vars": None,
        }
    ]


def test_download_rejects_unsupported_format(tmp_path: Path) -> None:
    output = tmp_path / "result.json"
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        [
            "download",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--format",
            "json",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 2
    assert "Unsupported format" in result.output
    assert client.created == []


def test_download_refuses_existing_output_without_force(tmp_path: Path) -> None:
    output = tmp_path / "result.csv"
    output.write_text("old", encoding="utf-8")
    client = Client()

    result = CliRunner().invoke(
        _app(client),
        [
            "download",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 7
    assert output.read_text(encoding="utf-8") == "old"
    assert client.created == []


def test_download_does_not_retry_side_effectful_export_creation(tmp_path: Path) -> None:
    class FailingExportClient(Client):
        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def create_download(
            self,
            sql: str,
            *,
            file_format: str = "csv",
            vars: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            self.attempts += 1
            raise ApiError(
                status=503,
                code="service_unavailable",
                detail="try again",
                request_id="req-1",
                retryable=True,
            )

    client = FailingExportClient()
    result = CliRunner().invoke(
        _app(client),
        [
            "download",
            "--sql",
            "SELECT employee_no FROM hr.employees",
            "--output",
            str(tmp_path / "result.csv"),
            "--retry",
            "2",
        ],
    )

    assert result.exit_code == 6
    assert client.attempts == 1


def test_download_column_permission_denial_uses_governance_exit_code(tmp_path: Path) -> None:
    class DeniedExportClient(Client):
        def create_download(
            self,
            sql: str,
            *,
            file_format: str = "csv",
            vars: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            raise ApiError(
                status=400,
                code="column_not_allowed",
                detail="Query references columns that do not exist or are not authorized",
                request_id="req-download-denied",
                retryable=False,
            )

    result = CliRunner().invoke(
        _app(DeniedExportClient()),
        [
            "download",
            "--sql",
            "SELECT secret FROM hr.employees",
            "--output",
            str(tmp_path / "result.csv"),
        ],
    )

    assert result.exit_code == 4
    assert "column_not_allowed" in result.stderr
    assert "secret" not in result.stderr

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import typer
from typer.testing import CliRunner

from intelli_warehouse_cli.app import create_app
from intelli_warehouse_cli.credentials import Credential


@dataclass
class FakeStore:
    credential: Credential | None = None
    saved: list[str] | None = None
    deleted: int = 0

    def resolve(self) -> Credential | None:
        return self.credential

    def save(self, api_key: str) -> None:
        self.saved = [api_key]
        self.credential = Credential(api_key=api_key, source="keychain")

    def delete(self) -> None:
        self.deleted += 1
        self.credential = None


class FakeClient:
    def __init__(self) -> None:
        self.calls = 0
        self.closed = False

    def tables(self) -> list[dict[str, Any]]:
        self.calls += 1
        return []

    def columns(self, table: str) -> list[dict[str, Any]]:
        return []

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
        self.closed = True


def _app(store: FakeStore, client: FakeClient) -> typer.Typer:
    return create_app(
        client_factory=lambda profile, api_key, proxy, no_proxy: client,
        credential_store_factory=lambda profile: store,
    )


def test_auth_login_verifies_key_before_saving_without_echoing_it() -> None:
    store = FakeStore()
    client = FakeClient()
    result = CliRunner().invoke(
        _app(store, client),
        ["auth", "login", "--profile", "dev", "--stdin"],
        input="secret-key\n",
    )

    assert result.exit_code == 0
    assert client.calls == 1
    assert client.closed is True
    assert store.saved == ["secret-key"]
    assert "secret-key" not in result.output


def test_auth_status_reports_source_without_printing_secret() -> None:
    store = FakeStore(credential=Credential(api_key="secret-key", source="environment"))

    result = CliRunner().invoke(_app(store, FakeClient()), ["auth", "status", "--profile", "dev"])

    assert result.exit_code == 0
    assert "environment" in result.output
    assert "secret-key" not in result.output


def test_auth_logout_deletes_only_selected_profile_store() -> None:
    store = FakeStore(credential=Credential(api_key="secret-key", source="keychain"))

    result = CliRunner().invoke(_app(store, FakeClient()), ["auth", "logout", "--profile", "test"])

    assert result.exit_code == 0
    assert store.deleted == 1
    assert "other profiles are unchanged" in result.output

"""Typer application assembly."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from typing import Annotated, Protocol

import typer

from intelli_warehouse_cli.client import WarehouseClient
from intelli_warehouse_cli.credentials import Credential, CredentialStore
from intelli_warehouse_cli.profiles import resolve_profile


class StoreLike(Protocol):
    def resolve(self) -> Credential | None: ...

    def save(self, api_key: str) -> None: ...

    def delete(self) -> None: ...


class ClientLike(Protocol):
    def tables(self) -> list[dict[str, object]]: ...

    def columns(self, table: str) -> list[dict[str, object]]: ...

    def close(self) -> None: ...


StoreFactory = Callable[[str], StoreLike]
ClientFactory = Callable[[str, str], ClientLike]


def create_app(
    *,
    client_factory: ClientFactory | None = None,
    credential_store_factory: StoreFactory | None = None,
) -> typer.Typer:
    store_factory = credential_store_factory or (lambda profile: CredentialStore(profile=profile))
    client_builder = client_factory or _build_client
    app = typer.Typer(no_args_is_help=True)
    auth_app = typer.Typer(no_args_is_help=True)
    app.add_typer(auth_app, name="auth")

    def _authenticated_client(profile: str) -> ClientLike:
        credential = store_factory(profile).resolve()
        if credential is None:
            typer.echo(f"Not authenticated for profile {profile}", err=True)
            raise typer.Exit(code=3)
        return client_builder(profile, credential.api_key)

    @auth_app.command("login")
    def auth_login(
        profile: Annotated[str, typer.Option("--profile")] = "dev",
        stdin: Annotated[bool, typer.Option("--stdin")] = False,
    ) -> None:
        api_key = sys.stdin.readline().strip() if stdin else typer.prompt("API key", hide_input=True)
        if not api_key:
            raise typer.BadParameter("API key must not be empty")

        client = client_builder(profile, api_key)
        try:
            client.tables()
        finally:
            client.close()

        store_factory(profile).save(api_key)
        typer.echo(f"Verified and saved API key for profile {profile}")

    @auth_app.command("status")
    def auth_status(
        profile: Annotated[str, typer.Option("--profile")] = "dev",
    ) -> None:
        credential = store_factory(profile).resolve()
        if credential is None:
            typer.echo(f"Not authenticated for profile {profile}")
            raise typer.Exit(code=1)
        typer.echo(f"Authenticated for profile {profile} via {credential.source}")

    @auth_app.command("logout")
    def auth_logout(
        profile: Annotated[str, typer.Option("--profile")] = "dev",
    ) -> None:
        store_factory(profile).delete()
        typer.echo(f"Removed credentials for profile {profile}")

    @app.command("tables")
    def tables_command(
        profile: Annotated[str, typer.Option("--profile")] = "dev",
    ) -> None:
        client = _authenticated_client(profile)
        try:
            tables = client.tables()
        finally:
            client.close()
        typer.echo(json.dumps(tables, ensure_ascii=False, separators=(",", ":")))

    @app.command("columns")
    def columns_command(
        table: Annotated[str, typer.Argument()],
        profile: Annotated[str, typer.Option("--profile")] = "dev",
    ) -> None:
        client = _authenticated_client(profile)
        try:
            columns = client.columns(table)
        finally:
            client.close()
        typer.echo(json.dumps(columns, ensure_ascii=False, separators=(",", ":")))

    return app


def _build_client(profile_name: str, api_key: str) -> WarehouseClient:
    profile = resolve_profile(profile_name, environ=os.environ)
    return WarehouseClient(
        base_url=profile.base_url,
        api_key=api_key,
    )

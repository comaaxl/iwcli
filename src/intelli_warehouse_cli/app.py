"""Typer application assembly."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from contextlib import suppress
from pathlib import Path
from typing import Annotated, Any, NoReturn, Protocol, TextIO
from uuid import uuid4

import httpx
import typer

from intelli_warehouse_cli.client import WarehouseClient, detect_client_platform
from intelli_warehouse_cli.credentials import Credential, CredentialStore
from intelli_warehouse_cli.errors import ApiError, StreamProtocolError, exit_code_for
from intelli_warehouse_cli.files import atomic_download, atomic_output
from intelli_warehouse_cli.output import (
    render_columns_table,
    render_compact_json,
    render_csv,
    render_json_array,
    render_ndjson_record,
    render_result_ndjson,
    render_table,
    render_tables_table,
)
from intelli_warehouse_cli.profiles import (
    PROFILE_NAMES,
    ProfileError,
    ProfilesConfig,
    resolve_profile,
    validate_proxy_url,
)
from intelli_warehouse_cli.retry import run_with_retries
from intelli_warehouse_cli.update import fetch_update_info, is_newer_version
from intelli_warehouse_cli.vars import VarsError, load_vars
from intelli_warehouse_cli.version import __version__


class StoreLike(Protocol):
    def resolve(self) -> Credential | None: ...

    def save(self, api_key: str) -> None: ...

    def delete(self) -> None: ...


class ClientLike(Protocol):
    def tables(self) -> list[dict[str, Any]]: ...

    def columns(self, table: str) -> list[dict[str, Any]]: ...

    def query(
        self,
        sql: str,
        *,
        vars: dict[str, Any] | None = None,
        query_id: str | None = None,
    ) -> dict[str, Any]: ...

    def query_stream(
        self,
        sql: str,
        *,
        vars: dict[str, Any] | None = None,
        query_id: str | None = None,
    ) -> Iterator[Any]: ...

    def cancel(self, query_id: str) -> bool: ...

    def create_download(
        self,
        sql: str,
        *,
        file_format: str = "csv",
        vars: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def download_file(self, url: str, output_path: Path) -> None: ...

    def download_stream(
        self,
        sql: str,
        output_path: Path,
        *,
        file_format: str = "csv",
        vars: dict[str, Any] | None = None,
    ) -> None: ...

    def close(self) -> None: ...


StoreFactory = Callable[[str], StoreLike]
ClientFactory = Callable[..., ClientLike]
ProxyOption = Annotated[str | None, typer.Option("--proxy", help="Use an explicit HTTP proxy for Warehouse requests")]
NoProxyOption = Annotated[bool, typer.Option("--no-proxy", help="Ignore profile and environment proxy settings")]
OperatorNoOption = Annotated[
    str | None,
    typer.Option("--operator-no", help="Operator employee number sent to Warehouse for audit"),
]
OperatorNameOption = Annotated[
    str | None,
    typer.Option("--operator-name", help="Operator display name sent to Warehouse for audit"),
]


def create_app(
    *,
    client_factory: ClientFactory | None = None,
    credential_store_factory: StoreFactory | None = None,
    stdout_is_tty: Callable[[], bool] | None = None,
    query_id_factory: Callable[[], str] | None = None,
) -> typer.Typer:
    store_factory = credential_store_factory or (lambda profile: CredentialStore(profile=profile))
    client_builder = client_factory or _build_client
    is_tty = stdout_is_tty or sys.stdout.isatty
    new_query_id = query_id_factory or (lambda: f"cli-{uuid4().hex}")
    app = typer.Typer(no_args_is_help=True)
    auth_app = typer.Typer(no_args_is_help=True)
    query_app = typer.Typer(no_args_is_help=True)
    update_app = typer.Typer(no_args_is_help=True)
    profile_app = typer.Typer(no_args_is_help=True)
    app.add_typer(auth_app, name="auth")
    app.add_typer(query_app, name="query")
    app.add_typer(update_app, name="update")
    app.add_typer(profile_app, name="profile")

    @app.callback(invoke_without_command=True)
    def main_callback(
        version: Annotated[
            bool,
            typer.Option("--version", is_eager=True),
        ] = False,
    ) -> None:
        if version:
            typer.echo(__version__)
            raise typer.Exit()

    @profile_app.command("list")
    def profile_list() -> None:
        config = ProfilesConfig()
        for name in PROFILE_NAMES:
            try:
                resolved = resolve_profile(name, environ=os.environ, config_path=config.path)
                proxy_suffix = f"\tproxy={resolved.proxy}" if resolved.proxy else ""
                typer.echo(f"{name}\t{resolved.base_url}{proxy_suffix}")
            except ProfileError:
                typer.echo(f"{name}\t(unset)")

    @profile_app.command("set")
    def profile_set(
        name_or_url: Annotated[str, typer.Argument()],
        base_url: Annotated[str | None, typer.Argument()] = None,
        proxy: ProxyOption = None,
        no_proxy: NoProxyOption = False,
    ) -> None:
        _validate_proxy_options(proxy, no_proxy)
        if base_url is None:
            name = "prod"
            resolved_base_url = name_or_url
        else:
            name = name_or_url
            resolved_base_url = base_url
        config = ProfilesConfig()
        try:
            config.set_base_url(name, resolved_base_url)
            if proxy is not None:
                config.set_proxy(name, proxy)
            elif no_proxy:
                config.clear_proxy(name)
            resolved = resolve_profile(name, environ=os.environ, config_path=config.path)
        except ProfileError as exc:
            _report_expected_error(exc)
        typer.echo(f"Set profile {name} base URL to {resolved.base_url}")

    def _validate_proxy_options(proxy: str | None, no_proxy: bool) -> None:
        if proxy is not None and no_proxy:
            raise typer.BadParameter("--proxy and --no-proxy cannot be used together")
        if proxy is not None:
            try:
                validate_proxy_url(proxy)
            except ProfileError as exc:
                raise typer.BadParameter(str(exc)) from exc

    def _authenticated_client(
        profile: str,
        proxy: str | None,
        no_proxy: bool,
        operator_no: str | None = None,
        operator_name: str | None = None,
    ) -> ClientLike:
        _validate_proxy_options(proxy, no_proxy)
        credential = store_factory(profile).resolve()
        if credential is None:
            typer.echo(f"Not authenticated for profile {profile}", err=True)
            raise typer.Exit(code=3)
        try:
            return client_builder(
                profile,
                credential.api_key,
                proxy,
                no_proxy,
                operator_no,
                operator_name,
            )
        except ProfileError as exc:
            _report_expected_error(exc)

    @auth_app.command("login")
    def auth_login(
        profile: Annotated[str, typer.Option("--profile")] = "prod",
        stdin: Annotated[bool, typer.Option("--stdin")] = False,
        proxy: ProxyOption = None,
        no_proxy: NoProxyOption = False,
        operator_no: OperatorNoOption = None,
        operator_name: OperatorNameOption = None,
    ) -> None:
        _validate_proxy_options(proxy, no_proxy)
        api_key = sys.stdin.readline().strip() if stdin else typer.prompt("API key", hide_input=True)
        if not api_key:
            raise typer.BadParameter("API key must not be empty")

        try:
            client = client_builder(
                profile,
                api_key,
                proxy,
                no_proxy,
                operator_no,
                operator_name,
            )
        except ProfileError as exc:
            _report_expected_error(exc)
        try:
            try:
                client.tables()
            except ApiError as exc:
                _report_api_error(exc)
            except (httpx.TransportError, TimeoutError, ConnectionError) as exc:
                _report_expected_error(exc)
        finally:
            client.close()

        store_factory(profile).save(api_key)
        typer.echo(f"Verified and saved API key for profile {profile}")

    @auth_app.command("status")
    def auth_status(
        profile: Annotated[str, typer.Option("--profile")] = "prod",
    ) -> None:
        credential = store_factory(profile).resolve()
        if credential is None:
            typer.echo(f"Not authenticated for profile {profile}")
            raise typer.Exit(code=1)
        typer.echo(f"Authenticated for profile {profile} via {credential.source}")

    @auth_app.command("logout")
    def auth_logout(
        profile: Annotated[str, typer.Option("--profile")] = "prod",
    ) -> None:
        store_factory(profile).delete()
        typer.echo(f"Removed credentials for profile {profile}; other profiles are unchanged")

    @app.command("tables")
    def tables_command(
        profile: Annotated[str, typer.Option("--profile")] = "prod",
        output_format: Annotated[str | None, typer.Option("--format")] = None,
        output_path: Annotated[Path | None, typer.Option("--output")] = None,
        force: Annotated[bool, typer.Option("--force")] = False,
        proxy: ProxyOption = None,
        no_proxy: NoProxyOption = False,
        operator_no: OperatorNoOption = None,
        operator_name: OperatorNameOption = None,
    ) -> None:
        client = _authenticated_client(profile, proxy, no_proxy, operator_no, operator_name)
        try:
            try:
                tables = client.tables()
            except ApiError as exc:
                _report_api_error(exc)
            except (httpx.TransportError, TimeoutError, ConnectionError) as exc:
                _report_expected_error(exc)
        finally:
            client.close()
        selected_format = _validate_metadata_output_format(output_format)
        effective_format = selected_format or "json"
        table_width = None if is_tty() else 240
        rendered = _render_tables_result(effective_format, tables, table_width)
        if output_path is None:
            typer.echo(rendered, nl=not rendered.endswith("\n"))
        else:
            try:
                with atomic_output(output_path, force=force) as output:
                    output.write(rendered)
                    if not rendered.endswith("\n"):
                        output.write("\n")
            except (FileExistsError, OSError) as exc:
                _report_file_error(exc)

    @app.command("columns")
    def columns_command(
        table: Annotated[str, typer.Argument()],
        profile: Annotated[str, typer.Option("--profile")] = "prod",
        output_format: Annotated[str | None, typer.Option("--format")] = None,
        output_path: Annotated[Path | None, typer.Option("--output")] = None,
        force: Annotated[bool, typer.Option("--force")] = False,
        proxy: ProxyOption = None,
        no_proxy: NoProxyOption = False,
        operator_no: OperatorNoOption = None,
        operator_name: OperatorNameOption = None,
    ) -> None:
        client = _authenticated_client(profile, proxy, no_proxy, operator_no, operator_name)
        try:
            try:
                columns = client.columns(table)
            except ApiError as exc:
                _report_api_error(exc)
            except (httpx.TransportError, TimeoutError, ConnectionError) as exc:
                _report_expected_error(exc)
        finally:
            client.close()
        selected_format = _validate_metadata_output_format(output_format)
        effective_format = selected_format or "json"
        table_width = None if is_tty() else 240
        rendered = _render_columns_result(effective_format, columns, table_width)
        if output_path is None:
            typer.echo(rendered, nl=not rendered.endswith("\n"))
        else:
            try:
                with atomic_output(output_path, force=force) as output:
                    output.write(rendered)
                    if not rendered.endswith("\n"):
                        output.write("\n")
            except (FileExistsError, OSError) as exc:
                _report_file_error(exc)

    @query_app.command("run")
    def query_run(
        sql: Annotated[str | None, typer.Option("--sql")] = None,
        sql_file: Annotated[Path | None, typer.Option("--file")] = None,
        use_stdin: Annotated[bool, typer.Option("--stdin")] = False,
        output_format: Annotated[str | None, typer.Option("--format")] = None,
        retries: Annotated[int, typer.Option("--retry")] = 0,
        variables: Annotated[list[str] | None, typer.Option("--var")] = None,
        vars_file: Annotated[Path | None, typer.Option("--vars-file")] = None,
        query_id: Annotated[str | None, typer.Option("--query-id")] = None,
        output_path: Annotated[Path | None, typer.Option("--output")] = None,
        force: Annotated[bool, typer.Option("--force")] = False,
        profile: Annotated[str, typer.Option("--profile")] = "prod",
        proxy: ProxyOption = None,
        no_proxy: NoProxyOption = False,
        operator_no: OperatorNoOption = None,
        operator_name: OperatorNameOption = None,
    ) -> None:
        statement = _read_sql(sql=sql, sql_file=sql_file, use_stdin=use_stdin)
        try:
            var_values = load_vars(variables or [], vars_file=vars_file)
        except VarsError as exc:
            raise typer.BadParameter(str(exc)) from exc

        selected_format = _validate_output_format(output_format)
        client = _authenticated_client(profile, proxy, no_proxy, operator_no, operator_name)
        effective_query_id = query_id or new_query_id()
        try:
            try:
                result = run_with_retries(
                    lambda: client.query(
                        statement,
                        vars=var_values or None,
                        query_id=effective_query_id,
                    ),
                    retries=retries,
                )
            except ValueError as exc:
                raise typer.BadParameter(str(exc)) from exc
            except ApiError as exc:
                _report_api_error(exc)
            except (httpx.TransportError, TimeoutError, ConnectionError) as exc:
                _report_expected_error(exc)
            except KeyboardInterrupt:
                with suppress(Exception):
                    client.cancel(effective_query_id)
                typer.echo("Query cancelled", err=True)
                raise typer.Exit(code=130) from None
        finally:
            client.close()

        effective_format = selected_format or "ndjson"
        rendered = _render_query_result(effective_format, result)
        if output_path is not None and effective_format == "csv":
            rendered = "\ufeff" + rendered
        if output_path is None:
            typer.echo(rendered, nl=not rendered.endswith("\n"))
        else:
            try:
                with atomic_output(output_path, force=force) as output:
                    output.write(rendered)
                    if not rendered.endswith("\n"):
                        output.write("\n")
            except (FileExistsError, OSError) as exc:
                _report_file_error(exc)

    @query_app.command("stream")
    def query_stream(
        sql: Annotated[str | None, typer.Option("--sql")] = None,
        sql_file: Annotated[Path | None, typer.Option("--file")] = None,
        use_stdin: Annotated[bool, typer.Option("--stdin")] = False,
        output_path: Annotated[Path | None, typer.Option("--output")] = None,
        force: Annotated[bool, typer.Option("--force")] = False,
        variables: Annotated[list[str] | None, typer.Option("--var")] = None,
        vars_file: Annotated[Path | None, typer.Option("--vars-file")] = None,
        query_id: Annotated[str | None, typer.Option("--query-id")] = None,
        profile: Annotated[str, typer.Option("--profile")] = "prod",
        proxy: ProxyOption = None,
        no_proxy: NoProxyOption = False,
        operator_no: OperatorNoOption = None,
        operator_name: OperatorNameOption = None,
    ) -> None:
        statement = _read_sql(sql=sql, sql_file=sql_file, use_stdin=use_stdin)
        try:
            var_values = load_vars(variables or [], vars_file=vars_file)
        except VarsError as exc:
            raise typer.BadParameter(str(exc)) from exc

        if output_path is not None and output_path.exists() and not force:
            _report_file_error(FileExistsError(f"Output file already exists: {output_path}"))

        client = _authenticated_client(profile, proxy, no_proxy, operator_no, operator_name)
        effective_query_id = query_id or new_query_id()
        try:
            try:
                records = client.query_stream(
                    statement,
                    vars=var_values or None,
                    query_id=effective_query_id,
                )
                if output_path is None:
                    _write_stream_records(records, None)
                else:
                    try:
                        with atomic_output(output_path, force=force) as output:
                            _write_stream_records(records, output)
                    except (FileExistsError, OSError) as exc:
                        _report_file_error(exc)
            except ApiError as exc:
                _report_api_error(exc)
            except StreamProtocolError as exc:
                _report_expected_error(exc)
            except (httpx.TransportError, TimeoutError, ConnectionError) as exc:
                _report_expected_error(exc)
            except KeyboardInterrupt:
                with suppress(Exception):
                    client.cancel(effective_query_id)
                typer.echo("Query cancelled", err=True)
                raise typer.Exit(code=130) from None
        finally:
            client.close()

    @app.command("download")
    def download_command(
        output_path: Annotated[Path, typer.Option("--output")],
        sql: Annotated[str | None, typer.Option("--sql")] = None,
        sql_file: Annotated[Path | None, typer.Option("--file")] = None,
        use_stdin: Annotated[bool, typer.Option("--stdin")] = False,
        file_format: Annotated[str, typer.Option("--format")] = "csv",
        variables: Annotated[list[str] | None, typer.Option("--var")] = None,
        vars_file: Annotated[Path | None, typer.Option("--vars-file")] = None,
        force: Annotated[bool, typer.Option("--force")] = False,
        retries: Annotated[int, typer.Option("--retry")] = 0,
        profile: Annotated[str, typer.Option("--profile")] = "prod",
        proxy: ProxyOption = None,
        no_proxy: NoProxyOption = False,
        operator_no: OperatorNoOption = None,
        operator_name: OperatorNameOption = None,
    ) -> None:
        statement = _read_sql(sql=sql, sql_file=sql_file, use_stdin=use_stdin)
        try:
            var_values = load_vars(variables or [], vars_file=vars_file)
        except VarsError as exc:
            raise typer.BadParameter(str(exc)) from exc
        if file_format not in {"csv", "text", "ndjson"}:
            raise typer.BadParameter("Unsupported format. Choose csv, text, or ndjson")
        if output_path.exists() and not force:
            _report_file_error(FileExistsError(f"Output file already exists: {output_path}"))

        client = _authenticated_client(profile, proxy, no_proxy, operator_no, operator_name)
        try:
            try:
                atomic_download(
                    output_path,
                    force=force,
                    writer=lambda temporary: run_with_retries(
                        lambda: client.download_stream(
                            statement,
                            temporary,
                            file_format=file_format,
                            vars=var_values or None,
                        ),
                        retries=retries,
                    ),
                )
            except ValueError as exc:
                raise typer.BadParameter(str(exc)) from exc
            except ApiError as exc:
                _report_api_error(exc)
            except (httpx.TransportError, TimeoutError, ConnectionError) as exc:
                _report_expected_error(exc)
            except (FileExistsError, OSError) as exc:
                _report_file_error(exc)
            except KeyboardInterrupt:
                typer.echo("Download cancelled", err=True)
                raise typer.Exit(code=130) from None
        finally:
            client.close()

    @app.command("version")
    def version_command() -> None:
        typer.echo(__version__)

    @app.command("completion")
    def completion_command(
        shell: Annotated[str, typer.Argument()] = "bash",
    ) -> None:
        scripts = {
            "bash": (
                "_iwcli_complete() {\n"
                "  local cur prev\n"
                '  cur="${COMP_WORDS[COMP_CWORD]}"\n'
                '  prev="${COMP_WORDS[COMP_CWORD-1]}"\n'
                '  case "$prev" in\n'
                "    iwcli) COMPREPLY=( $(compgen -W "
                "'auth tables columns query download completion update version' -- \"$cur\") );;\n"
                "    auth) COMPREPLY=( $(compgen -W 'login status logout' -- \"$cur\") );;\n"
                "    query) COMPREPLY=( $(compgen -W 'run stream' -- \"$cur\") );;\n"
                "    update) COMPREPLY=( $(compgen -W '--check' -- \"$cur\") );;\n"
                "  esac\n"
                "}\n"
                "complete -F _iwcli_complete iwcli"
            ),
            "zsh": (
                "#compdef iwcli\n"
                "_iwcli() {\n"
                "  local -a commands\n"
                "  commands=(auth tables columns query download completion update version)\n"
                "  _describe 'command' commands\n"
                "}\n"
                '_iwcli "$@"'
            ),
            "fish": (
                "complete -c iwcli -f -a 'auth tables columns query download completion update version'\n"
                "complete -c iwcli -n '__fish_seen_subcommand_from auth' -a 'login status logout'\n"
                "complete -c iwcli -n '__fish_seen_subcommand_from query' -a 'run stream'"
            ),
            "powershell": (
                "Register-ArgumentCompleter -Native -CommandName iwcli -ScriptBlock {\n"
                "  param($wordToComplete)\n"
                "  'auth','tables','columns','query','download','completion','update','version' |\n"
                '    Where-Object { $_ -like "$wordToComplete*" }\n'
                "}"
            ),
        }
        script = scripts.get(shell)
        if script is None:
            raise typer.BadParameter("Unsupported shell. Choose bash, zsh, fish, or powershell")
        typer.echo(script)

    @update_app.callback(invoke_without_command=True)
    def update_callback(
        check: Annotated[bool, typer.Option("--check")] = False,
    ) -> None:
        if not check:
            typer.echo("Use --check to look for a newer version", err=True)
            raise typer.Exit(code=2)
        typer.echo(f"Current version: {__version__}")
        update_url = os.environ.get("WAREHOUSE_CLI_UPDATE_URL", "").strip()
        if not update_url:
            typer.echo("Update source is not configured; no changes made.")
            return
        try:
            update = fetch_update_info(update_url)
        except Exception as exc:
            typer.echo(f"Unable to check for updates: {exc}", err=True)
            raise typer.Exit(code=6) from exc
        if is_newer_version(update.latest_version, __version__):
            suffix = f" {update.download_url}" if update.download_url else ""
            typer.echo(f"Update available: {update.latest_version}{suffix}")
        else:
            typer.echo("Already up to date.")

    return app


def _build_client(
    profile_name: str,
    api_key: str,
    proxy: str | None,
    no_proxy: bool,
    operator_no: str | None = None,
    operator_name: str | None = None,
) -> WarehouseClient:
    profile = resolve_profile(
        profile_name,
        environ=os.environ,
        proxy_override=proxy,
        no_proxy=no_proxy,
    )
    return WarehouseClient(
        base_url=profile.base_url,
        api_key=api_key,
        client_version=__version__,
        client_platform=detect_client_platform(),
        operator_no=operator_no,
        operator_name=operator_name,
        proxy=profile.proxy,
    )


def _read_sql(*, sql: str | None, sql_file: Path | None, use_stdin: bool) -> str:
    selected = sum(value is not None and value != "" for value in (sql, sql_file)) + int(use_stdin)
    if selected > 1:
        raise typer.BadParameter("Use only one of --sql, --file, or --stdin")
    if sql_file is not None:
        try:
            statement = sql_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise typer.BadParameter(f"Unable to read SQL file: {sql_file}") from exc
    elif sql is not None:
        statement = sql
    else:
        statement = sys.stdin.read()
    statement = statement.strip()
    if not statement:
        raise typer.BadParameter("SQL must not be empty")
    return statement


def _render_query_result(output_format: str, result: dict[str, object]) -> str:
    if output_format == "json":
        return render_compact_json(result)
    if output_format == "csv":
        return render_csv(result)
    if output_format == "table":
        return render_table(result)
    if output_format == "ndjson":
        return render_result_ndjson(result)
    raise typer.BadParameter("Unsupported format. Choose json, ndjson, csv, or table")


def _render_tables_result(output_format: str, tables: list[dict[str, Any]], width: int | None = None) -> str:
    if output_format == "json":
        return render_json_array(tables)
    if output_format == "table":
        return render_tables_table(tables, width=width)
    raise typer.BadParameter("Unsupported format. Choose json or table")


def _render_columns_result(output_format: str, columns: list[dict[str, Any]], width: int | None = None) -> str:
    if output_format == "json":
        return render_json_array(columns)
    if output_format == "table":
        return render_columns_table(columns, width=width)
    raise typer.BadParameter("Unsupported format. Choose json or table")


def _validate_metadata_output_format(output_format: str | None) -> str | None:
    if output_format is not None and output_format not in {"json", "table"}:
        raise typer.BadParameter("Unsupported format. Choose json or table")
    return output_format


def _validate_output_format(output_format: str | None) -> str | None:
    if output_format is not None and output_format not in {"json", "ndjson", "csv", "table"}:
        raise typer.BadParameter("Unsupported format. Choose json, ndjson, csv, or table")
    return output_format


def _report_api_error(error: ApiError) -> NoReturn:
    request_suffix = f" request_id={error.request_id}" if error.request_id else ""
    typer.echo(f"{error.code}: {error.detail}{request_suffix}", err=True)
    raise typer.Exit(code=exit_code_for(error))


def _report_expected_error(error: BaseException) -> NoReturn:
    code = getattr(error, "code", None)
    if code is None:
        network_error = isinstance(error, (httpx.TransportError, TimeoutError, ConnectionError))
        code = "network_error" if network_error else "usage_error"
    typer.echo(f"{code}: {error}", err=True)
    raise typer.Exit(code=exit_code_for(error))


def _report_file_error(error: OSError) -> NoReturn:
    typer.echo(str(error), err=True)
    raise typer.Exit(code=7)


def _write_stream_records(records: Iterator[Any], output: TextIO | None) -> None:
    saw_meta = False
    column_count: int | None = None
    terminal: str | None = None
    for record in records:
        line = render_ndjson_record(record) + "\n"
        if output is None:
            sys.stdout.write(line)
            sys.stdout.flush()
        else:
            output.write(line)
            output.flush()
        if terminal is not None:
            raise StreamProtocolError("Stream contained records after its terminal record")
        if isinstance(record, dict) and record.get("type") == "meta":
            columns = record.get("columns")
            if saw_meta or not isinstance(columns, list):
                raise StreamProtocolError("Stream contained an invalid meta record")
            saw_meta = True
            column_count = len(columns)
        elif isinstance(record, list):
            if not saw_meta or (column_count is not None and len(record) != column_count):
                raise StreamProtocolError("Stream contained an invalid row record")
        elif isinstance(record, dict) and record.get("type") in {"end", "error"}:
            if not saw_meta:
                raise StreamProtocolError("Stream terminal record arrived before the meta record")
            terminal = str(record["type"])
        else:
            raise StreamProtocolError("Stream contained an unknown record")
        if isinstance(record, dict) and record.get("type") == "error":
            raise StreamProtocolError(
                str(record.get("detail") or "Stream ended with an error record"),
                code=str(record.get("code") or "stream_failed"),
            )
    if terminal != "end":
        raise StreamProtocolError("Stream ended without an end record")

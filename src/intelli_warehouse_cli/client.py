"""Reusable HTTP client for the Warehouse `/api/v1` API."""

from __future__ import annotations

import json
import os
import platform
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote, urljoin, urlsplit

import httpx

from intelli_warehouse_cli.errors import StreamProtocolError, raise_for_status
from intelli_warehouse_cli.version import __version__

DEFAULT_CONNECT_TIMEOUT_SECONDS = 10.0
DEFAULT_QUERY_READ_TIMEOUT_SECONDS = 300.0
DEFAULT_DOWNLOAD_READ_TIMEOUT_SECONDS = 1200.0
DEFAULT_WRITE_TIMEOUT_SECONDS = 60.0
DEFAULT_POOL_TIMEOUT_SECONDS = 10.0


def _positive_timeout_from_env(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def default_request_timeout() -> httpx.Timeout:
    return httpx.Timeout(
        connect=DEFAULT_CONNECT_TIMEOUT_SECONDS,
        read=_positive_timeout_from_env("WAREHOUSE_CLI_TIMEOUT", DEFAULT_QUERY_READ_TIMEOUT_SECONDS),
        write=DEFAULT_WRITE_TIMEOUT_SECONDS,
        pool=DEFAULT_POOL_TIMEOUT_SECONDS,
    )


def default_download_timeout() -> httpx.Timeout:
    return httpx.Timeout(
        connect=DEFAULT_CONNECT_TIMEOUT_SECONDS,
        read=_positive_timeout_from_env(
            "WAREHOUSE_CLI_DOWNLOAD_TIMEOUT",
            DEFAULT_DOWNLOAD_READ_TIMEOUT_SECONDS,
        ),
        write=DEFAULT_WRITE_TIMEOUT_SECONDS,
        pool=DEFAULT_POOL_TIMEOUT_SECONDS,
    )


def detect_client_platform() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = "arm64" if machine in {"arm64", "aarch64"} else "x64" if machine in {"x86_64", "amd64"} else machine
    return f"{system}-{arch}"


def _iter_ndjson_lines(response: httpx.Response) -> Iterator[str]:
    """按 NDJSON 的 LF 分隔逐行读取，避免 splitlines 误拆 Unicode 行分隔符。"""
    buffer = ""
    for text in response.iter_text():
        buffer += text
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            if line.endswith("\r"):
                line = line[:-1]
            yield line
    if buffer:
        if buffer.endswith("\r"):
            buffer = buffer[:-1]
        if buffer:
            yield buffer


class WarehouseClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        client_name: str = "iwcli",
        client_version: str = __version__,
        client_platform: str = detect_client_platform(),
        operator_no: str | None = None,
        operator_name: str | None = None,
        timeout: float | httpx.Timeout | None = None,
        download_timeout: float | httpx.Timeout | None = None,
        proxy: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        request_timeout = default_request_timeout() if timeout is None else timeout
        download_request_timeout = default_download_timeout() if download_timeout is None else download_timeout
        self._download_timeout = download_request_timeout
        client_headers = {
            "X-Warehouse-Client-Name": client_name,
            "X-Warehouse-Client-Version": client_version,
            "X-Warehouse-Client-Platform": client_platform,
        }
        if operator_no is not None:
            client_headers["X-Warehouse-Operator-No"] = quote(operator_no, safe="")
        if operator_name is not None:
            client_headers["X-Warehouse-Operator-Name"] = quote(operator_name, safe="")
        self._http = httpx.Client(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                **client_headers,
            },
            timeout=request_timeout,
            trust_env=False,
            proxy=proxy,
            transport=transport,
        )
        self._download_http = httpx.Client(
            base_url=self.base_url,
            headers=client_headers,
            timeout=download_request_timeout,
            trust_env=False,
            proxy=proxy,
            transport=transport,
        )

    def tables(self) -> list[dict[str, Any]]:
        response = self._http.get("/api/v1/tables")
        raise_for_status(response)
        return cast(list[dict[str, Any]], response.json()["tables"])

    def columns(self, table: str) -> list[dict[str, Any]]:
        encoded_table = quote(table, safe=".")
        response = self._http.get(f"/api/v1/tables/{encoded_table}/columns")
        raise_for_status(response)
        return cast(list[dict[str, Any]], response.json()["columns"])

    def query(
        self,
        sql: str,
        *,
        vars: Mapping[str, Any] | None = None,
        query_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"sql": sql}
        if vars is not None:
            payload["vars"] = dict(vars)
        if query_id is not None:
            payload["query_id"] = query_id
        response = self._http.post("/api/v1/query", json=payload)
        raise_for_status(response)
        return cast(dict[str, Any], response.json())

    def query_stream(
        self,
        sql: str,
        *,
        vars: Mapping[str, Any] | None = None,
        query_id: str | None = None,
    ) -> Iterator[Any]:
        payload: dict[str, Any] = {"sql": sql}
        if vars is not None:
            payload["vars"] = dict(vars)
        if query_id is not None:
            payload["query_id"] = query_id
        with self._http.stream("POST", "/api/v1/query/stream", json=payload) as response:
            if response.status_code >= 400:
                response.read()
            raise_for_status(response)
            saw_meta = False
            column_count: int | None = None
            terminal: str | None = None
            for line in _iter_ndjson_lines(response):
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise StreamProtocolError("Stream contained invalid JSON") from exc
                if terminal is not None:
                    raise StreamProtocolError("Stream contained records after its terminal record")
                if isinstance(record, dict) and record.get("type") == "meta":
                    if saw_meta:
                        raise StreamProtocolError("Stream contained more than one meta record")
                    columns = record.get("columns")
                    if not isinstance(columns, list):
                        raise StreamProtocolError("Stream meta record is missing columns")
                    saw_meta = True
                    column_count = len(columns)
                elif isinstance(record, list):
                    if not saw_meta:
                        raise StreamProtocolError("Stream row arrived before the meta record")
                    if column_count is not None and len(record) != column_count:
                        raise StreamProtocolError("Stream row width does not match the meta record")
                elif isinstance(record, dict) and record.get("type") in {"end", "error"}:
                    if not saw_meta:
                        raise StreamProtocolError("Stream terminal record arrived before the meta record")
                    terminal = cast(str, record["type"])
                else:
                    raise StreamProtocolError("Stream contained an unknown record")
                yield record
            if terminal is None:
                raise StreamProtocolError("Stream ended without a terminal record")
            if terminal == "error":
                raise StreamProtocolError("Stream ended with an error record", code="stream_failed")

    def cancel(self, query_id: str) -> bool:
        response = self._http.post("/api/v1/query/cancel", json={"query_id": query_id})
        raise_for_status(response)
        return bool(response.json()["cancelled"])

    def create_download(
        self,
        sql: str,
        *,
        file_format: str = "csv",
        vars: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"sql": sql, "file_format": file_format}
        if vars is not None:
            payload["vars"] = dict(vars)
        response = self._http.post("/api/v1/download", json=payload)
        raise_for_status(response)
        return cast(dict[str, Any], response.json())

    def download_file(self, url: str, output_path: Path) -> None:
        resolved_url = self._same_origin_download_url(url)
        with self._download_http.stream("GET", resolved_url) as response:
            if 300 <= response.status_code < 400:
                raise ValueError("Download redirects are not allowed")
            raise_for_status(response)
            with output_path.open("wb") as output:
                for chunk in response.iter_bytes():
                    output.write(chunk)

    def download_stream(
        self,
        sql: str,
        output_path: Path,
        *,
        file_format: str = "csv",
        vars: Mapping[str, Any] | None = None,
    ) -> None:
        """Run a governed query and stream the decoded export directly to disk."""
        payload: dict[str, Any] = {"sql": sql, "file_format": file_format}
        if vars is not None:
            payload["vars"] = dict(vars)
        with self._http.stream(
            "POST",
            "/api/v1/download/stream",
            json=payload,
            timeout=self._download_timeout,
        ) as response:
            if response.status_code >= 400:
                response.read()
            raise_for_status(response)
            with output_path.open("wb") as output:
                for chunk in response.iter_bytes():
                    output.write(chunk)

    def _same_origin_download_url(self, url: str) -> str:
        resolved = urljoin(f"{self.base_url}/", url)
        base = urlsplit(self.base_url)
        target = urlsplit(resolved)
        default_ports = {"http": 80, "https": 443}

        def origin(parts: Any) -> tuple[str, str, int | None]:
            scheme = parts.scheme.lower()
            port = parts.port or default_ports.get(scheme)
            return scheme, (parts.hostname or "").lower(), port

        if origin(base) != origin(target):
            raise ValueError("Download URL must use the configured Warehouse origin")
        return resolved

    def close(self) -> None:
        self._http.close()
        self._download_http.close()

    def __enter__(self) -> WarehouseClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

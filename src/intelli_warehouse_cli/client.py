"""Reusable HTTP client for the Warehouse `/api/v1` API."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

import httpx

from intelli_warehouse_cli.errors import raise_for_status


class WarehouseClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        client_name: str = "iwcli",
        client_version: str = "0.1.0",
        client_platform: str = "unknown",
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = httpx.Client(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "X-Warehouse-Client-Name": client_name,
                "X-Warehouse-Client-Version": client_version,
                "X-Warehouse-Client-Platform": client_platform,
            },
            timeout=timeout,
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
            raise_for_status(response)
            for line in response.iter_lines():
                if line:
                    yield json.loads(line)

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
        with self._http.stream("GET", url) as response:
            raise_for_status(response)
            with output_path.open("wb") as output:
                for chunk in response.iter_bytes():
                    output.write(chunk)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> WarehouseClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

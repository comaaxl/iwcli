from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from intelli_warehouse_cli.client import WarehouseClient


class ApiHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        assert self.headers["Authorization"] == "Bearer key-1"
        self._json(
            200,
            {"tables": [{"schema": "dwa", "table_name": "orders"}]},
        )

    def do_POST(self) -> None:
        assert self.headers["Authorization"] == "Bearer key-1"
        length = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(length))
        assert self.path == "/api/v1/query"
        assert payload["sql"] == "SELECT 1"
        self._json(
            200,
            {
                "columns": ["value"],
                "column_types": ["integer"],
                "rows": [[1]],
                "row_count": 1,
                "max_rows": 100,
                "truncated": False,
            },
        )

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _json(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def _server() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        address = server.server_address
        host = str(address[0])
        port = int(address[1])
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


class ProxyHandler(BaseHTTPRequestHandler):
    hits = 0

    def do_GET(self) -> None:
        type(self).hits += 1
        body = json.dumps({"tables": [{"schema": "proxy", "table_name": "used"}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


@contextmanager
def _proxy_server() -> Iterator[str]:
    ProxyHandler.hits = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), ProxyHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        address = server.server_address
        yield f"http://{address[0]}:{address[1]}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_client_round_trips_against_mock_api_server() -> None:
    with _server() as base_url, WarehouseClient(base_url=base_url, api_key="key-1") as client:
        assert client.tables() == [{"schema": "dwa", "table_name": "orders"}]
        assert client.query("SELECT 1")["rows"] == [[1]]


def test_client_ignores_environment_proxy_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    with _server() as base_url, _proxy_server() as proxy_url:
        monkeypatch.setenv("HTTP_PROXY", proxy_url)
        monkeypatch.setenv("HTTPS_PROXY", proxy_url)
        monkeypatch.setenv("ALL_PROXY", proxy_url)
        monkeypatch.setenv("NO_PROXY", "")
        monkeypatch.setenv("no_proxy", "")

        with WarehouseClient(base_url=base_url, api_key="key-1") as client:
            assert client.tables() == [{"schema": "dwa", "table_name": "orders"}]

        assert ProxyHandler.hits == 0


def test_client_uses_explicit_proxy() -> None:
    with (
        _proxy_server() as proxy_url,
        WarehouseClient(
            base_url="http://warehouse.invalid",
            api_key="key-1",
            proxy=proxy_url,
        ) as client,
    ):
        assert client.tables() == [{"schema": "proxy", "table_name": "used"}]

    assert ProxyHandler.hits == 1

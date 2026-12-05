from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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


def test_client_round_trips_against_mock_api_server() -> None:
    with _server() as base_url, WarehouseClient(base_url=base_url, api_key="key-1") as client:
        assert client.tables() == [{"schema": "dwa", "table_name": "orders"}]
        assert client.query("SELECT 1")["rows"] == [[1]]

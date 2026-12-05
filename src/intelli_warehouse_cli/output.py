"""Query result renderers for terminal and pipeline output."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from rich.console import Console
from rich.table import Table


def render_compact_json(result: dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def render_ndjson_record(record: Any) -> str:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def render_result_ndjson(result: dict[str, Any]) -> str:
    records: list[Any] = [
        {
            "type": "meta",
            "columns": result["columns"],
            "column_types": result["column_types"],
            "max_rows": result["max_rows"],
        },
        *result["rows"],
        {
            "type": "end",
            "row_count": result["row_count"],
            "truncated": result["truncated"],
        },
    ]
    return "".join(render_ndjson_record(record) + "\n" for record in records)


def render_csv(result: dict[str, Any]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(result["columns"])
    for row in result["rows"]:
        writer.writerow(["" if value is None else value for value in row])
    return output.getvalue()


def render_table(result: dict[str, Any]) -> str:
    table = Table(show_header=True, header_style="bold")
    for column in result["columns"]:
        table.add_column(str(column), overflow="fold")
    for row in result["rows"]:
        table.add_row(*["NULL" if value is None else str(value) for value in row])
    output = io.StringIO()
    Console(file=output, force_terminal=False, color_system=None, width=120).print(table)
    return output.getvalue()

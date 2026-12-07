"""Query result renderers for terminal and pipeline output."""

from __future__ import annotations

import csv
import io
import json
import shutil
from typing import Any

from rich.console import Console
from rich.table import Table


def render_compact_json(result: dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def render_json_array(items: list[Any]) -> str:
    return json.dumps(items, ensure_ascii=False, separators=(",", ":"))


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
    columns = [str(column) for column in result["columns"]]
    rows = result["rows"]
    width = _terminal_width()
    if _should_transpose(columns, rows, width):
        return _render_transposed_table(columns, rows, width)
    return _render_horizontal_table(columns, rows, width)


def render_tables_table(tables: list[dict[str, Any]]) -> str:
    if not tables:
        return "(no tables)"

    table = Table(show_header=True, header_style="bold")
    table.add_column("Table", overflow="ellipsis", no_wrap=True, max_width=64)
    table.add_column("Name", overflow="ellipsis", no_wrap=True, max_width=32)
    table.add_column("Domain", overflow="ellipsis", no_wrap=True, max_width=24)
    table.add_column("Description", overflow="ellipsis", no_wrap=True, max_width=64)
    for item in tables:
        schema = str(item.get("schema") or "")
        table_name = str(item.get("table_name") or "")
        qualified_name = f"{schema}.{table_name}" if schema else table_name
        table.add_row(
            qualified_name,
            str(item.get("name_zh") or ""),
            str(item.get("domain") or ""),
            str(item.get("description") or ""),
        )

    output = io.StringIO()
    Console(file=output, force_terminal=False, color_system=None, width=_terminal_width()).print(table)
    return output.getvalue()


def _terminal_width() -> int:
    try:
        columns = shutil.get_terminal_size(fallback=(120, 24)).columns
    except (OSError, ValueError):
        columns = 120
    return max(60, min(columns, 200))


def _format_cell(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _should_transpose(columns: list[str], rows: list[Any], width: int) -> bool:
    if len(columns) > 8:
        return True

    total = 0
    for index, column in enumerate(columns):
        value_widths = [len(_format_cell(row[index])) for row in rows if index < len(row)]
        column_width = max(len(column), max(value_widths, default=0))
        total += min(column_width, 40) + 3
        if total > width:
            return True
    return False


def _render_horizontal_table(columns: list[str], rows: list[Any], width: int) -> str:
    table = Table(show_header=True, header_style="bold")
    for column in columns:
        table.add_column(column, overflow="ellipsis", no_wrap=True, max_width=40)
    for row in rows:
        table.add_row(*[_format_cell(value) for value in row])

    output = io.StringIO()
    Console(file=output, force_terminal=False, color_system=None, width=width).print(table)
    return output.getvalue()


def _render_transposed_table(columns: list[str], rows: list[Any], width: int) -> str:
    output = io.StringIO()
    console = Console(file=output, force_terminal=False, color_system=None, width=width)
    for index, row in enumerate(rows, start=1):
        if index > 1:
            console.print()
        console.print(f"Record {index}")
        table = Table(show_header=False, pad_edge=False)
        table.add_column("Field", style="bold", overflow="fold", max_width=40)
        table.add_column("Value", overflow="fold", max_width=max(40, width - 45))
        for column, value in zip(columns, row, strict=True):
            table.add_row(column, _format_cell(value))
        console.print(table)
    return output.getvalue()

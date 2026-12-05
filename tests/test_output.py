from __future__ import annotations

import json

from intelli_warehouse_cli.output import render_compact_json, render_csv, render_table


def test_compact_json_preserves_query_result_contract() -> None:
    result = {
        "columns": ["employee_no", "active"],
        "column_types": ["text", "boolean"],
        "rows": [["E001", True]],
        "row_count": 1,
        "max_rows": 100,
        "truncated": False,
    }

    rendered = render_compact_json(result)

    assert json.loads(rendered) == result


def test_csv_uses_columns_once_and_formats_nulls_as_empty() -> None:
    result = {
        "columns": ["employee_no", "note"],
        "column_types": ["text", "text"],
        "rows": [["E001", None], ["E,002", "quoted"]],
        "row_count": 2,
        "max_rows": 100,
        "truncated": False,
    }

    assert render_csv(result) == 'employee_no,note\nE001,\n"E,002",quoted\n'


def test_table_renders_headers_and_row_values() -> None:
    result = {
        "columns": ["employee_no", "active"],
        "column_types": ["text", "boolean"],
        "rows": [["E001", True]],
        "row_count": 1,
        "max_rows": 100,
        "truncated": False,
    }

    rendered = render_table(result)

    assert "employee_no" in rendered
    assert "active" in rendered
    assert "E001" in rendered

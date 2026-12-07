from __future__ import annotations

import json

from intelli_warehouse_cli.output import (
    render_columns_table,
    render_compact_json,
    render_csv,
    render_ndjson_record,
    render_result_ndjson,
    render_table,
    render_tables_table,
)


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

    assert render_csv(result) == '"employee_no","note"\n"E001",""\n"E,002","quoted"\n'


def test_csv_quotes_numeric_looking_text_values_as_text() -> None:
    result = {
        "columns": ["cust_id", "amount"],
        "column_types": ["numeric", "numeric"],
        "rows": [["272022120012520", "120.50"]],
        "row_count": 1,
        "max_rows": 100,
        "truncated": False,
    }

    assert render_csv(result) == '"cust_id","amount"\n"272022120012520","120.50"\n'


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
    assert "…" not in rendered
    assert "+" in rendered
    assert "|" in rendered


def test_table_transposes_wide_results_for_readability() -> None:
    result = {
        "columns": [f"column_{index}" for index in range(12)],
        "column_types": ["text"] * 12,
        "rows": [["value"] * 12],
        "row_count": 1,
        "max_rows": 100,
        "truncated": False,
    }

    rendered = render_table(result)

    assert "Record 1" in rendered
    assert "column_0" in rendered
    assert "column_11" in rendered
    assert "value" in rendered
    assert "…" not in rendered
    assert "+" in rendered
    assert "|" in rendered


def test_table_formats_json_cells_as_readable_json() -> None:
    result = {
        "columns": ["id", "payload"],
        "column_types": ["bigint", "jsonb"],
        "rows": [["1", {"name": "测试", "active": True}]],
        "row_count": 1,
        "max_rows": 100,
        "truncated": False,
    }

    rendered = render_table(result)

    assert '"name":"测试"' in rendered
    assert "true" in rendered
    assert "…" not in rendered


def test_tables_table_uses_qualified_name_and_readable_columns() -> None:
    description = "按天分区记录各平台/部门/干部的考核指标达成情况。"
    notes = "常用业务指标口径，按天分区。"
    example_sql = "SELECT * FROM dwa.orders WHERE day_id = 20261206"
    rendered = render_tables_table(
        [
            {
                "schema": "dwa",
                "table_name": "orders",
                "name_zh": "订单表",
                "domain": "销售",
                "description": description,
                "notes": notes,
                "example_sql": example_sql,
            }
        ],
        width=200,
    )

    assert "dwa" in rendered
    assert "orders" in rendered
    assert "订单表" in rendered
    assert "销售" in rendered
    assert description in rendered
    assert notes in rendered
    assert example_sql in rendered
    assert "…" not in rendered
    assert "+" in rendered
    assert "|" in rendered


def test_columns_table_renders_full_metadata_without_ellipsis() -> None:
    comment = "按天分区记录各平台/部门/干部的考核指标达成情况。"
    rendered = render_columns_table(
        [
            {
                "ordinal_position": 1,
                "column_name": "day_id",
                "data_type": "integer",
                "is_nullable": "NO",
                "column_default": "nextval('day_id_seq'::regclass)",
                "character_maximum_length": None,
                "numeric_precision": 32,
                "numeric_scale": 0,
                "datetime_precision": None,
                "udt_name": "int4",
                "is_partition_column": True,
                "col_comment": comment,
            }
        ],
        width=200,
    )

    assert "day_id" in rendered
    assert "integer" in rendered
    assert "NO" in rendered
    assert "nextval" in rendered
    assert "32" in rendered
    assert "int4" in rendered
    assert "是" in rendered
    assert comment in rendered
    assert "…" not in rendered
    assert "+" in rendered
    assert "|" in rendered


def test_render_ndjson_record_escapes_unicode_line_separators() -> None:
    value = "line\u0085line\u2028line\u2029line"

    text = render_ndjson_record([value])

    assert "\u0085" not in text
    assert "\u2028" not in text
    assert "\u2029" not in text
    assert json.loads(text) == [value]


def test_render_result_ndjson_escapes_unicode_line_separators_in_rows() -> None:
    result = {
        "columns": ["value"],
        "column_types": ["text"],
        "rows": [["line\u0085line\u2028line\u2029line"]],
        "row_count": 1,
        "max_rows": 100,
        "truncated": False,
    }

    text = render_result_ndjson(result)

    assert "\u0085" not in text
    assert "\u2028" not in text
    assert "\u2029" not in text
    assert [json.loads(line) for line in text.split("\n") if line][1] == ["line\u0085line\u2028line\u2029line"]

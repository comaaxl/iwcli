from __future__ import annotations

import json
from pathlib import Path

from intelli_warehouse_cli.vars import load_vars


def test_vars_file_preserves_json_types_and_token_strings(tmp_path: Path) -> None:
    path = tmp_path / "vars.json"
    path.write_text(
        json.dumps(
            {
                "day_id": 20261205,
                "active": True,
                "deleted_at": None,
                "name": "alice",
                "regions": ["north", "south"],
                "token": "${keep_me}",
            }
        ),
        encoding="utf-8",
    )

    values = load_vars([], vars_file=path)

    assert values == {
        "day_id": 20261205,
        "active": True,
        "deleted_at": None,
        "name": "alice",
        "regions": ["north", "south"],
        "token": "${keep_me}",
    }


def test_inline_vars_accept_typed_values_and_override_file(tmp_path: Path) -> None:
    path = tmp_path / "vars.json"
    path.write_text('{"active": false, "limit": 10}', encoding="utf-8")

    values = load_vars(
        [
            "active=true",
            "limit=20",
            "name=alice",
            "regions=[\"north\",\"south\"]",
        ],
        vars_file=path,
    )

    assert values == {
        "active": True,
        "limit": 20,
        "name": "alice",
        "regions": ["north", "south"],
    }

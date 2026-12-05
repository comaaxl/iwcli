"""Typed query variable loading for CLI commands."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any


class VarsError(ValueError):
    """Raised when query variables cannot be loaded."""


def load_vars(inline: Sequence[str], *, vars_file: Path | None) -> dict[str, Any]:
    values = _load_file(vars_file) if vars_file is not None else {}
    for assignment in inline:
        name, separator, raw_value = assignment.partition("=")
        if not separator or not name:
            raise VarsError(f"Invalid variable assignment: {assignment}")
        values[name] = _parse_value(raw_value)
    return values


def _load_file(path: Path) -> dict[str, Any]:
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise VarsError(f"Unable to read vars file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise VarsError(f"Invalid JSON vars file: {path}") from exc
    if not isinstance(raw, dict):
        raise VarsError("Vars file must contain a JSON object")
    return {str(name): value for name, value in raw.items()}


def _parse_value(raw_value: str) -> Any:
    try:
        return json.loads(raw_value)
    except json.JSONDecodeError:
        return raw_value

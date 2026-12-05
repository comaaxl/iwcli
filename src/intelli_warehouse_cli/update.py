"""Read-only update availability checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class UpdateInfo:
    latest_version: str
    download_url: str | None = None


def fetch_update_info(url: str, *, timeout: float = 5.0) -> UpdateInfo:
    response = httpx.get(url, timeout=timeout)
    response.raise_for_status()
    raw: Any = response.json()
    if not isinstance(raw, dict) or not isinstance(raw.get("version"), str):
        raise ValueError("Update manifest must contain a version string")
    download_url = raw.get("download_url")
    return UpdateInfo(
        latest_version=raw["version"],
        download_url=download_url if isinstance(download_url, str) else None,
    )


def is_newer_version(latest: str, current: str) -> bool:
    return _version_tuple(latest) > _version_tuple(current)


def _version_tuple(value: str) -> tuple[int, ...]:
    parts: list[int] = []
    for part in value.split("."):
        digits = "".join(character for character in part if character.isdigit())
        parts.append(int(digits or 0))
    return tuple(parts)

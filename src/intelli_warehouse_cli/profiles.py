"""CLI profile selection and endpoint resolution."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

ProfileName = Literal["dev", "test", "prod"]
_DEFAULT_BASE_URLS: dict[ProfileName, str | None] = {
    "dev": "http://127.0.0.1:8000",
    "test": "http://10.211.55.5:8000",
    "prod": None,
}


class ProfileError(ValueError):
    """Raised when a profile cannot be resolved safely."""


@dataclass(frozen=True)
class Profile:
    name: ProfileName
    base_url: str


def resolve_profile(name: str | None, *, environ: Mapping[str, str]) -> Profile:
    selected = name or environ.get("WAREHOUSE_PROFILE") or "dev"
    if selected not in _DEFAULT_BASE_URLS:
        raise ProfileError(f"Unknown profile: {selected}")
    profile = selected
    base_url = environ.get("WAREHOUSE_BASE_URL", "").strip() or _DEFAULT_BASE_URLS[profile]
    if not base_url:
        raise ProfileError(f"WAREHOUSE_BASE_URL is required for profile: {profile}")
    return Profile(name=profile, base_url=base_url.rstrip("/"))

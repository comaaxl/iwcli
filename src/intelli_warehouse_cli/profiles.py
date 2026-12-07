"""CLI profile selection and endpoint resolution."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from platformdirs import user_config_dir

ProfileName = Literal["dev", "test", "prod"]
_DEFAULT_BASE_URLS: dict[ProfileName, str | None] = {
    "dev": "http://127.0.0.1:8000",
    "test": None,
    "prod": None,
}
PROFILE_NAMES: tuple[str, ...] = ("dev", "test", "prod")


class ProfileError(ValueError):
    """Raised when a profile cannot be resolved safely."""


@dataclass(frozen=True)
class Profile:
    name: ProfileName
    base_url: str


class ProfilesConfig:
    """Persistent per-profile base URL overrides.

    The file is intentionally simple JSON and is stored next to the credential
    file under the platform config directory. It is not secret, but we still
    write it with 0600 to keep the CLI's local state consistent.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (Path(user_config_dir("intelli-warehouse-cli")) / "config.json")

    def get_base_url(self, profile: str) -> str | None:
        self._ensure_known_profile(profile)
        profiles = self._load().get("profiles")
        if not isinstance(profiles, dict):
            return None
        entry = profiles.get(profile)
        if entry is None:
            return None
        if not isinstance(entry, dict):
            raise ProfileError(f"Invalid profile entry for {profile}: expected an object")
        base_url = entry.get("base_url")
        if base_url is None:
            return None
        if not isinstance(base_url, str) or not base_url.strip():
            raise ProfileError(f"Invalid base_url for profile {profile}")
        return base_url.strip()

    def set_base_url(self, profile: str, base_url: str) -> None:
        self._ensure_known_profile(profile)
        cleaned = base_url.strip().rstrip("/")
        if not cleaned:
            raise ProfileError("base_url must not be empty")
        if not cleaned.startswith(("http://", "https://")):
            raise ProfileError("base_url must start with http:// or https://")

        data = self._load()
        profiles = data.get("profiles")
        if not isinstance(profiles, dict):
            profiles = {}
        profiles[profile] = {"base_url": cleaned}
        data["profiles"] = profiles
        self._write(data)

    def _ensure_known_profile(self, profile: str) -> None:
        if profile not in _DEFAULT_BASE_URLS:
            raise ProfileError(f"Unknown profile: {profile}")

    def _load(self) -> dict[str, Any]:
        try:
            raw: Any = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except OSError:
            return {}
        except json.JSONDecodeError as exc:
            raise ProfileError(f"Unable to parse profile config: {self.path}") from exc
        if not isinstance(raw, dict):
            raise ProfileError(f"Profile config must be a JSON object: {self.path}")
        return raw

    def _write(self, data: Mapping[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(dict(data), ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.chmod(0o600)
        temporary.replace(self.path)


def resolve_profile(
    name: str | None,
    *,
    environ: Mapping[str, str],
    config_path: Path | None = None,
) -> Profile:
    selected = name or environ.get("WAREHOUSE_PROFILE") or "dev"
    if selected not in _DEFAULT_BASE_URLS:
        raise ProfileError(f"Unknown profile: {selected}")

    base_url: str | None = environ.get("WAREHOUSE_BASE_URL", "").strip()
    if not base_url:
        base_url = ProfilesConfig(config_path).get_base_url(selected)
    if not base_url:
        base_url = _DEFAULT_BASE_URLS[selected]
    if not base_url:
        raise ProfileError(
            f"WAREHOUSE_BASE_URL is required for profile {selected}; "
            f"set it with `iwcli profile set {selected} https://你的服务地址`"
        )

    return Profile(name=selected, base_url=base_url.rstrip("/"))

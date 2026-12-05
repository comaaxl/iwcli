"""Credential resolution and secure fallback storage."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

import keyring
from platformdirs import user_config_dir

KEYCHAIN_SERVICE = "intelli-warehouse-cli"
CredentialSource = Literal["environment", "keychain", "file"]


@dataclass(frozen=True)
class Credential:
    api_key: str
    source: CredentialSource


class Keychain(Protocol):
    def get_password(self, service: str, username: str) -> str | None: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


class _KeyringKeychain:
    def get_password(self, service: str, username: str) -> str | None:
        return keyring.get_password(service, username)

    def set_password(self, service: str, username: str, password: str) -> None:
        keyring.set_password(service, username, password)

    def delete_password(self, service: str, username: str) -> None:
        keyring.delete_password(service, username)


class CredentialStore:
    def __init__(
        self,
        *,
        profile: str,
        credential_path: Path | None = None,
        keychain: Keychain | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self.profile = profile
        self.credential_path = credential_path or (
            Path(user_config_dir("intelli-warehouse-cli")) / "credentials.json"
        )
        self._keychain = keychain or _KeyringKeychain()
        self._environ = environ if environ is not None else os.environ

    def resolve(self) -> Credential | None:
        environment_key = self._environ.get("WAREHOUSE_API_KEY", "").strip()
        if environment_key:
            return Credential(api_key=environment_key, source="environment")

        try:
            keychain_key = self._keychain.get_password(KEYCHAIN_SERVICE, self.profile)
        except Exception:
            keychain_key = None
        if keychain_key:
            return Credential(api_key=keychain_key, source="keychain")

        file_key = self._read_file().get(self.profile)
        if file_key:
            return Credential(api_key=file_key, source="file")
        return None

    def save(self, api_key: str) -> None:
        value = api_key.strip()
        if not value:
            raise ValueError("API key must not be empty")
        try:
            self._keychain.set_password(KEYCHAIN_SERVICE, self.profile, value)
            return
        except Exception:
            pass

        entries = self._read_file()
        entries[self.profile] = value
        self._write_file(entries)

    def delete(self) -> None:
        with suppress(Exception):
            self._keychain.delete_password(KEYCHAIN_SERVICE, self.profile)

        entries = self._read_file()
        if entries.pop(self.profile, None) is not None:
            self._write_file(entries)

    def _read_file(self) -> dict[str, str]:
        try:
            mode = stat.S_IMODE(self.credential_path.stat().st_mode)
        except FileNotFoundError:
            return {}
        if mode & 0o077:
            raise PermissionError(f"credential file must not be accessible by group or others: {self.credential_path}")
        try:
            raw: Any = json.loads(self.credential_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {
            str(profile): value
            for profile, value in raw.items()
            if isinstance(value, str) and value
        }

    def _write_file(self, entries: Mapping[str, str]) -> None:
        self.credential_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.credential_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(dict(entries), ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.chmod(0o600)
        temporary.replace(self.credential_path)

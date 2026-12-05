from __future__ import annotations

import stat
from pathlib import Path

from intelli_warehouse_cli.credentials import CredentialStore


class FakeKeychain:
    def __init__(self, value: str | None = None) -> None:
        self.value = value
        self.deleted: list[tuple[str, str]] = []

    def get_password(self, service: str, username: str) -> str | None:
        return self.value

    def set_password(self, service: str, username: str, password: str) -> None:
        self.value = password

    def delete_password(self, service: str, username: str) -> None:
        self.deleted.append((service, username))
        self.value = None


class UnavailableKeychain(FakeKeychain):
    def set_password(self, service: str, username: str, password: str) -> None:
        raise RuntimeError("keychain unavailable")


def test_credentials_prioritize_environment_then_keychain_then_file(tmp_path: Path) -> None:
    path = tmp_path / "credentials.json"
    path.write_text('{"dev": "file-key"}', encoding="utf-8")
    path.chmod(0o600)
    keychain = FakeKeychain("keychain-key")

    environment = CredentialStore(
        profile="dev",
        credential_path=path,
        keychain=keychain,
        environ={"WAREHOUSE_API_KEY": "env-key"},
    ).resolve()
    assert environment is not None
    assert environment.api_key == "env-key"
    assert environment.source == "environment"

    keychain_value = CredentialStore(
        profile="dev",
        credential_path=path,
        keychain=keychain,
        environ={},
    ).resolve()
    assert keychain_value is not None
    assert keychain_value.api_key == "keychain-key"
    assert keychain_value.source == "keychain"

    file_value = CredentialStore(
        profile="dev",
        credential_path=path,
        keychain=FakeKeychain(),
        environ={},
    ).resolve()
    assert file_value is not None
    assert file_value.api_key == "file-key"
    assert file_value.source == "file"


def test_credential_fallback_file_is_written_with_0600_permissions(tmp_path: Path) -> None:
    path = tmp_path / "credentials.json"
    store = CredentialStore(
        profile="dev",
        credential_path=path,
        keychain=UnavailableKeychain(),
        environ={},
    )

    store.save("fallback-key")

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    resolved = store.resolve()
    assert resolved is not None
    assert resolved.api_key == "fallback-key"
    assert resolved.source == "file"

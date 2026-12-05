from __future__ import annotations

import hashlib
import importlib.util
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _installer_module():
    spec = importlib.util.spec_from_file_location("install_cli", ROOT / "scripts" / "install_cli.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _archive(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "iwcli-0.1.0-linux-x64"
    source.mkdir()
    binary = source / "iwcli"
    binary.write_bytes(b"binary")
    (source / "README.md").write_text("readme", encoding="utf-8")
    archive = tmp_path / "iwcli-0.1.0-linux-x64.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(source, arcname=source.name)
    checksums = tmp_path / "SHA256SUMS"
    checksums.write_text(
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n",
        encoding="utf-8",
    )
    return archive, checksums


def test_unix_installer_validates_checksum_and_installs_binary(tmp_path: Path) -> None:
    archive, checksums = _archive(tmp_path)
    install_dir = tmp_path / "bin"

    result = subprocess.run(
        [
            "bash",
            str(ROOT / "scripts" / "install.sh"),
            str(archive),
            str(install_dir),
            str(checksums),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    installed = install_dir / "iwcli"
    assert installed.read_bytes() == b"binary"
    assert installed.stat().st_mode & 0o111
    assert str(install_dir) in result.stdout


def test_unix_installer_rejects_bad_checksum(tmp_path: Path) -> None:
    archive, checksums = _archive(tmp_path)
    checksums.write_text("0" * 64 + f"  {archive.name}\n", encoding="utf-8")
    install_dir = tmp_path / "bin"

    result = subprocess.run(
        [
            "bash",
            str(ROOT / "scripts" / "install.sh"),
            str(archive),
            str(install_dir),
            str(checksums),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert not (install_dir / "iwcli").exists()


def test_tar_extraction_falls_back_when_filter_is_unsupported(tmp_path: Path, monkeypatch) -> None:
    archive, _ = _archive(tmp_path)
    destination = tmp_path / "extracted"
    original = tarfile.TarFile.extractall

    def legacy_extractall(self, path=".", members=None, *, numeric_owner=False, filter=None):
        if filter is not None:
            raise TypeError("extractall() got an unexpected keyword argument 'filter'")
        return original(self, path, members=members, numeric_owner=numeric_owner)

    monkeypatch.setattr(tarfile.TarFile, "extractall", legacy_extractall)
    _installer_module()._extract(archive, destination)

    assert (destination / "iwcli-0.1.0-linux-x64" / "iwcli").read_bytes() == b"binary"


def test_installer_rejects_tar_path_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "iwcli-0.1.0-linux-x64.tar.gz"
    outside = tmp_path / "outside" / "iwcli"
    outside.parent.mkdir()
    outside.write_bytes(b"binary")
    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(outside, arcname="../outside/iwcli")
    checksums = tmp_path / "SHA256SUMS"
    checksums.write_text(
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            "bash",
            str(ROOT / "scripts" / "install.sh"),
            str(archive),
            str(tmp_path / "bin"),
            str(checksums),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "unsafe path" in result.stderr

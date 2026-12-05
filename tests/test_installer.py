from __future__ import annotations

import hashlib
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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

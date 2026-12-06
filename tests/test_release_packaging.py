from __future__ import annotations

import hashlib
import tarfile
import zipfile
from pathlib import Path

from intelli_warehouse_cli.release import build_release_archive


def test_release_archive_contains_binary_readme_and_checksum(tmp_path: Path) -> None:
    binary = tmp_path / "iwcli"
    binary.write_bytes(b"binary")
    readme = tmp_path / "README.md"
    readme.write_text("# iwcli\n", encoding="utf-8")

    archive, checksums = build_release_archive(
        binary=binary,
        readme=readme,
        version="0.1.0",
        target="macos-arm64",
        output_dir=tmp_path / "dist",
    )

    assert archive.name == "iwcli-0.1.0-macos-arm64.tar.gz"
    with tarfile.open(archive, "r:gz") as bundle:
        names = bundle.getnames()
    assert "iwcli-0.1.0-macos-arm64/iwcli" in names
    assert "iwcli-0.1.0-macos-arm64/README.md" in names
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert checksums.read_text(encoding="utf-8") == f"{digest}  {archive.name}\n"


def test_release_archive_contains_chinese_manuals(tmp_path: Path) -> None:
    binary = tmp_path / "iwcli"
    binary.write_bytes(b"binary")
    readme = tmp_path / "README.md"
    readme.write_text("# iwcli\n", encoding="utf-8")
    cli_manual = tmp_path / "iwcli操作手册.md"
    cli_manual.write_text("# iwcli 操作手册\n", encoding="utf-8")
    client_manual = tmp_path / "WarehouseClient开发手册.md"
    client_manual.write_text("# WarehouseClient 开发手册\n", encoding="utf-8")

    archive, _ = build_release_archive(
        binary=binary,
        readme=readme,
        manuals=(cli_manual, client_manual),
        version="0.1.0",
        target="macos-arm64",
        output_dir=tmp_path / "dist",
    )

    with tarfile.open(archive, "r:gz") as bundle:
        names = bundle.getnames()
    assert "iwcli-0.1.0-macos-arm64/docs/iwcli操作手册.md" in names
    assert "iwcli-0.1.0-macos-arm64/docs/WarehouseClient开发手册.md" in names


def test_windows_release_uses_zip_archive(tmp_path: Path) -> None:
    binary = tmp_path / "iwcli.exe"
    binary.write_bytes(b"windows-binary")
    readme = tmp_path / "README.md"
    readme.write_text("# iwcli\n", encoding="utf-8")

    archive, _ = build_release_archive(
        binary=binary,
        readme=readme,
        version="0.1.0",
        target="windows-x64",
        output_dir=tmp_path / "dist",
    )

    with zipfile.ZipFile(archive) as bundle:
        assert "iwcli-0.1.0-windows-x64/iwcli.exe" in bundle.namelist()


def test_release_checksums_accumulate_archives_and_wheel(tmp_path: Path) -> None:
    binary = tmp_path / "iwcli"
    binary.write_bytes(b"binary")
    readme = tmp_path / "README.md"
    readme.write_text("# iwcli\n", encoding="utf-8")
    wheel = tmp_path / "intelli_warehouse_cli-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    output_dir = tmp_path / "dist"

    first, checksums = build_release_archive(
        binary=binary,
        readme=readme,
        version="0.1.0",
        target="macos-arm64",
        output_dir=output_dir,
        extra_artifacts=(wheel,),
    )
    second, _ = build_release_archive(
        binary=binary,
        readme=readme,
        version="0.1.0",
        target="linux-x64",
        output_dir=output_dir,
    )

    contents = checksums.read_text(encoding="utf-8")
    assert first.name in contents
    assert second.name in contents
    assert wheel.name in contents
    assert contents.count("\n") == 3

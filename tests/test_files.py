from __future__ import annotations

from pathlib import Path

from intelli_warehouse_cli.files import atomic_download, atomic_output


def test_atomic_output_replaces_target_only_after_success(tmp_path: Path) -> None:
    target = tmp_path / "result.csv"

    with atomic_output(target) as output:
        output.write("employee_no\nE001\n")
        assert not target.exists()

    assert target.read_text(encoding="utf-8") == "employee_no\nE001\n"
    assert not list(tmp_path.glob(".result.csv.*.tmp"))


def test_atomic_output_rejects_existing_file_without_force(tmp_path: Path) -> None:
    target = tmp_path / "result.csv"
    target.write_text("old", encoding="utf-8")

    try:
        with atomic_output(target):
            pass
    except FileExistsError:
        pass
    else:
        raise AssertionError("existing target should be rejected")

    assert target.read_text(encoding="utf-8") == "old"


def test_atomic_output_force_overwrites_and_removes_temp_on_failure(tmp_path: Path) -> None:
    target = tmp_path / "result.csv"
    target.write_text("old", encoding="utf-8")

    with atomic_output(target, force=True) as output:
        output.write("new")

    assert target.read_text(encoding="utf-8") == "new"

    try:
        with atomic_output(target, force=True) as output:
            output.write("partial")
            raise RuntimeError("stream failed")
    except RuntimeError:
        pass

    assert target.read_text(encoding="utf-8") == "new"
    assert not list(tmp_path.glob(".result.csv.*.tmp"))


def test_atomic_download_streams_to_temp_before_replace(tmp_path: Path) -> None:
    target = tmp_path / "download.csv"

    def _writer(path: Path) -> None:
        path.write_bytes(b"employee_no\nE001\n")

    atomic_download(target, force=False, writer=_writer)

    assert target.read_bytes() == b"employee_no\nE001\n"
    assert not list(tmp_path.glob(".download.csv.*.tmp"))

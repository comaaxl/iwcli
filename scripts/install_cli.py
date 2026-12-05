#!/usr/bin/env python3
"""Checksum-verified iwcli installer."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--checksums", type=Path, required=True)
    parser.add_argument("--install-dir", type=Path, required=True)
    args = parser.parse_args()

    expected = _expected_digest(args.checksums, args.archive.name)
    actual = hashlib.sha256(args.archive.read_bytes()).hexdigest()
    if not hmac.compare_digest(expected, actual):
        raise SystemExit("checksum verification failed")

    args.install_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        extraction_dir = Path(temporary)
        _extract(args.archive, extraction_dir)
        candidates = [
            path
            for path in extraction_dir.rglob("*")
            if path.is_file() and path.name in {"iwcli", "iwcli.exe"}
        ]
        if len(candidates) != 1:
            raise SystemExit("archive must contain exactly one iwcli executable")
        destination = args.install_dir / candidates[0].name
        shutil.copy2(candidates[0], destination)
        destination.chmod(0o755)

    print(f"Installed iwcli to {destination}")
    if str(args.install_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"Add {args.install_dir} to PATH to run iwcli from any directory.")
    return 0


def _expected_digest(path: Path, archive_name: str) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if name.strip().removeprefix("*") == archive_name:
            return digest.strip()
    raise SystemExit(f"checksum not found for {archive_name}")


def _extract(archive: Path, destination: Path) -> None:
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                target = destination / member.filename
                if destination not in target.parents and target != destination:
                    raise SystemExit("archive contains an unsafe path")
            bundle.extractall(destination)
        return
    with tarfile.open(archive, "r:*") as bundle:
        bundle.extractall(destination, filter="data")


if __name__ == "__main__":
    raise SystemExit(main())

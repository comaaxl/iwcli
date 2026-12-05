#!/usr/bin/env python3
"""Build a standalone iwcli executable for the current runner."""

from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = (
    "macos-arm64",
    "macos-x64",
    "windows-x64",
    "linux-x64",
    "linux-arm64",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS)
    parser.add_argument("--list-targets", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.list_targets:
        print("\n".join(TARGETS))
        return 0
    if args.target is None:
        parser.error("--target is required when building")
    if not _matches_current_runner(args.target):
        parser.error(f"target {args.target} must be built on a matching platform runner")

    output_dir = args.output_dir or ROOT / "dist" / args.target
    work_dir = ROOT / "build" / args.target
    spec_dir = work_dir / "spec"
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    spec_dir.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--name",
        "iwcli",
        "--distpath",
        str(output_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(spec_dir),
        str(ROOT / "scripts" / "iwcli_entry.py"),
    ]
    subprocess.run(command, cwd=ROOT, check=True)
    print(output_dir / _binary_name())
    return 0


def _matches_current_runner(target: str) -> bool:
    system = "macos" if sys.platform == "darwin" else "windows" if sys.platform == "win32" else "linux"
    machine = platform.machine().lower()
    arch = "arm64" if machine in {"arm64", "aarch64"} else "x64"
    return target == f"{system}-{arch}"


def _binary_name() -> str:
    return "iwcli.exe" if sys.platform == "win32" else "iwcli"


if __name__ == "__main__":
    raise SystemExit(main())

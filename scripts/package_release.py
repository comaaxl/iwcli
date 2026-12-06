#!/usr/bin/env python3
"""Create a release archive and SHA-256 checksum."""

from __future__ import annotations

import argparse
from pathlib import Path

from intelli_warehouse_cli.release import build_release_archive

ROOT = Path(__file__).resolve().parents[1]
DOCS_ROOT = ROOT / "docs" if (ROOT / "docs").is_dir() else ROOT.parent / "docs"
DEFAULT_MANUALS = (
    DOCS_ROOT / "iwcli操作手册.md",
    DOCS_ROOT / "WarehouseClient开发手册.md",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--readme", type=Path, default=ROOT / "README.md")
    parser.add_argument("--manual", type=Path, action="append")
    parser.add_argument("--wheel", type=Path, action="append", default=[])
    args = parser.parse_args()
    manuals = tuple(args.manual) if args.manual else DEFAULT_MANUALS
    archive, checksums = build_release_archive(
        binary=args.binary,
        readme=args.readme,
        version=args.version,
        target=args.target,
        output_dir=args.output_dir,
        extra_artifacts=tuple(args.wheel),
        manuals=manuals,
    )
    print(archive)
    print(checksums)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

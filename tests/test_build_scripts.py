from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_build_script_lists_supported_platform_targets() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/build_binary.py", "--list-targets"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.splitlines() == [
        "macos-arm64",
        "macos-x64",
        "windows-x64",
        "linux-x64",
        "linux-arm64",
    ]
    assert all(
        (ROOT / "scripts" / wrapper).is_file()
        for wrapper in (
            "build-macos-arm64.sh",
            "build-macos-x64.sh",
            "build-windows-x64.ps1",
            "build-linux-x64.sh",
            "build-linux-arm64.sh",
        )
    )

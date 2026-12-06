from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_distribution_manifest_and_release_checklist_are_release_ready() -> None:
    manifest = json.loads(
        (ROOT / "distribution" / "manifest.example.json").read_text(encoding="utf-8")
    )
    checklist = (ROOT / "distribution" / "RELEASE_CHECKLIST.md").read_text(encoding="utf-8")

    targets = {artifact["target"] for artifact in manifest["artifacts"]}
    assert targets == {
        "macos-arm64",
        "macos-x64",
        "windows-x64",
        "linux-x64",
        "linux-arm64",
        "wheel",
    }
    assert manifest["source_repository"] == "GitHub private main repository"
    assert "GitLab" in checklist
    assert "SHA-256" in checklist
    assert "源码仍只在 GitHub" in checklist


def test_chinese_user_and_developer_manuals_are_linked() -> None:
    repo_root = ROOT.parent
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert (repo_root / "docs" / "iwcli操作手册.md").is_file()
    assert (repo_root / "docs" / "WarehouseClient开发手册.md").is_file()
    assert "docs/iwcli操作手册.md" in readme
    assert "docs/WarehouseClient开发手册.md" in readme

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_distribution_manifest_and_release_checklist_are_release_ready() -> None:
    manifest = json.loads((ROOT / "distribution" / "manifest.example.json").read_text(encoding="utf-8"))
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
    assert manifest["source_repository"] == "https://github.com/comaaxl/iwcli"
    assert "GitLab" in checklist
    assert "SHA-256" in checklist
    assert "公开 GitHub 独立仓库" in checklist
    assert "iwcli --version" in checklist


def test_chinese_user_and_developer_manuals_are_linked() -> None:
    docs_root = ROOT / "docs" if (ROOT / "docs").is_dir() else ROOT.parent / "docs"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert (docs_root / "iwcli操作手册.md").is_file()
    assert (docs_root / "WarehouseClient开发手册.md").is_file()
    assert "docs/iwcli操作手册.md" in readme
    assert "docs/WarehouseClient开发手册.md" in readme
    assert "cd cli" not in (docs_root / "iwcli操作手册.md").read_text(encoding="utf-8")
    assert "cd cli" not in (docs_root / "WarehouseClient开发手册.md").read_text(encoding="utf-8")

from __future__ import annotations

import tomllib
from pathlib import Path


def test_cli_project_has_lockfile_and_setuptools_build_backend() -> None:
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))

    assert Path("uv.lock").is_file()
    assert project["build-system"]["build-backend"] == "setuptools.build_meta"
    assert project["tool"]["setuptools"]["packages"]["find"]["where"] == ["src"]

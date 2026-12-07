from __future__ import annotations

from typer.testing import CliRunner

from intelli_warehouse_cli.app import create_app
from intelli_warehouse_cli.profiles import ProfilesConfig


def test_profile_set_and_list_persist_to_config_file(tmp_path, monkeypatch) -> None:
    config = ProfilesConfig(tmp_path / "config.json")
    monkeypatch.setattr("intelli_warehouse_cli.app.ProfilesConfig", lambda: config)
    monkeypatch.delenv("WAREHOUSE_BASE_URL", raising=False)

    app = create_app()
    runner = CliRunner()

    set_result = runner.invoke(app, ["profile", "set", "prod", "https://warehouse.example.com"])
    list_result = runner.invoke(app, ["profile", "list"])

    assert set_result.exit_code == 0
    assert "https://warehouse.example.com" in set_result.output
    assert list_result.exit_code == 0
    assert "prod\thttps://warehouse.example.com" in list_result.output
    assert "test\thttp://10.211.55.5:8000" in list_result.output

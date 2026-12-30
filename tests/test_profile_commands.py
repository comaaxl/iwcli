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

    set_result = runner.invoke(
        app,
        ["profile", "set", "prod", "https://warehouse.example.com", "--proxy", "http://proxy.example.com:8080"],
    )
    list_result = runner.invoke(app, ["profile", "list"])
    clear_result = runner.invoke(
        app,
        ["profile", "set", "prod", "https://warehouse.example.com", "--no-proxy"],
    )
    direct_list_result = runner.invoke(app, ["profile", "list"])

    assert set_result.exit_code == 0
    assert "https://warehouse.example.com" in set_result.output
    assert list_result.exit_code == 0
    assert "prod\thttps://warehouse.example.com" in list_result.output
    assert "proxy=http://proxy.example.com:8080" in list_result.output
    assert "test\t(unset)" in list_result.output
    assert clear_result.exit_code == 0
    assert config.get_proxy("prod") is None
    assert direct_list_result.exit_code == 0
    assert "prod\thttps://warehouse.example.com" in direct_list_result.output.splitlines()


def test_profile_set_without_name_defaults_to_prod(tmp_path, monkeypatch) -> None:
    config = ProfilesConfig(tmp_path / "config.json")
    monkeypatch.setattr("intelli_warehouse_cli.app.ProfilesConfig", lambda: config)
    monkeypatch.delenv("WAREHOUSE_BASE_URL", raising=False)

    app = create_app()
    runner = CliRunner()

    result = runner.invoke(
        app,
        ["profile", "set", "https://warehouse.example.com"],
    )

    assert result.exit_code == 0
    assert config.get_base_url("prod") == "https://warehouse.example.com"

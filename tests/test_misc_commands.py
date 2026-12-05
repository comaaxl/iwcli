from __future__ import annotations

from typer.testing import CliRunner

from intelli_warehouse_cli.app import create_app
from intelli_warehouse_cli.update import is_newer_version
from intelli_warehouse_cli.version import __version__


def test_version_command_and_option_output_current_version() -> None:
    app = create_app()
    runner = CliRunner()

    command_result = runner.invoke(app, ["version"])
    option_result = runner.invoke(app, ["--version"])

    assert command_result.exit_code == 0
    assert command_result.output.strip() == __version__
    assert option_result.exit_code == 0
    assert option_result.output.strip() == __version__


def test_completion_outputs_shell_specific_script() -> None:
    result = CliRunner().invoke(create_app(), ["completion", "bash"])

    assert result.exit_code == 0
    assert "iwcli" in result.output
    assert "complete" in result.output


def test_update_check_never_modifies_installation() -> None:
    result = CliRunner().invoke(
        create_app(),
        ["update", "--check"],
        env={"WAREHOUSE_CLI_UPDATE_URL": ""},
    )

    assert result.exit_code == 0
    assert f"Current version: {__version__}" in result.output


def test_update_version_comparison_is_numeric() -> None:
    assert is_newer_version("0.1.10", "0.1.9") is True
    assert is_newer_version("0.1.0", "0.1.0") is False

from __future__ import annotations

import pytest

from intelli_warehouse_cli.profiles import ProfileError, ProfilesConfig, resolve_profile


def test_profile_selection_priority_and_base_url_override(tmp_path) -> None:
    selected = resolve_profile(
        "dev",
        environ={
            "WAREHOUSE_PROFILE": "test",
            "WAREHOUSE_BASE_URL": "http://127.0.0.1:9000",
        },
        config_path=tmp_path / "config.json",
    )
    assert selected.name == "dev"
    assert selected.base_url == "http://127.0.0.1:9000"

    config = ProfilesConfig(tmp_path / "config.json")
    config.set_base_url("prod", "https://prod.example.com")
    config.set_base_url("test", "http://test.example.com")
    from_environment = resolve_profile(
        None,
        environ={"WAREHOUSE_PROFILE": "test"},
        config_path=config.path,
    )
    assert from_environment.name == "prod"
    assert from_environment.base_url == "https://prod.example.com"

    default = resolve_profile(None, environ={}, config_path=config.path)
    assert default.name == "prod"
    assert default.base_url == "https://prod.example.com"


def test_config_file_overrides_builtin_defaults_for_every_profile(tmp_path) -> None:
    config = ProfilesConfig(tmp_path / "config.json")
    config.set_base_url("dev", "http://localhost:9001/")
    config.set_base_url("test", "http://localhost:9002")
    config.set_base_url("prod", "https://warehouse.example.com")

    assert resolve_profile("dev", environ={}, config_path=config.path).base_url == "http://localhost:9001"
    assert resolve_profile("test", environ={}, config_path=config.path).base_url == "http://localhost:9002"
    assert resolve_profile("prod", environ={}, config_path=config.path).base_url == "https://warehouse.example.com"


def test_environment_variable_still_beats_config_file(tmp_path) -> None:
    config = ProfilesConfig(tmp_path / "config.json")
    config.set_base_url("test", "http://config.example.com")

    selected = resolve_profile(
        "test",
        environ={"WAREHOUSE_BASE_URL": "http://env.example.com"},
        config_path=config.path,
    )

    assert selected.base_url == "http://env.example.com"


def test_profile_proxy_resolution_priority(tmp_path) -> None:
    config = ProfilesConfig(tmp_path / "config.json")
    config.set_base_url("prod", "https://warehouse.example.com")
    config.set_proxy("prod", "http://config-proxy.example.com:8080")

    from_config = resolve_profile("prod", environ={}, config_path=config.path)
    from_environment = resolve_profile(
        "prod",
        environ={"WAREHOUSE_PROXY": "http://env-proxy.example.com:8080"},
        config_path=config.path,
    )

    assert from_config.proxy == "http://config-proxy.example.com:8080"
    assert from_environment.proxy == "http://env-proxy.example.com:8080"

    explicit = resolve_profile(
        "prod",
        environ={"WAREHOUSE_PROXY": "not-a-valid-url"},
        config_path=config.path,
        proxy_override="http://cli-proxy.example.com:8080",
    )
    direct = resolve_profile(
        "prod",
        environ={"WAREHOUSE_PROXY": "not-a-valid-url"},
        config_path=config.path,
        no_proxy=True,
    )

    assert explicit.proxy == "http://cli-proxy.example.com:8080"
    assert direct.proxy is None

    config.clear_proxy("prod")
    assert resolve_profile("prod", environ={}, config_path=config.path).proxy is None


def test_proxy_configuration_rejects_invalid_urls(tmp_path) -> None:
    config = ProfilesConfig(tmp_path / "config.json")

    with pytest.raises(ProfileError, match="http:// or https://"):
        config.set_proxy("prod", "proxy.example.com:8080")

    with pytest.raises(ProfileError, match="http:// or https://"):
        resolve_profile(
            "prod",
            environ={
                "WAREHOUSE_BASE_URL": "https://warehouse.example.com",
                "WAREHOUSE_PROXY": "socks5://proxy.example.com:1080",
            },
            config_path=config.path,
        )


def test_set_base_url_rejects_unknown_profile_and_bad_url(tmp_path) -> None:
    config = ProfilesConfig(tmp_path / "config.json")

    with pytest.raises(ProfileError, match="Unknown profile"):
        config.set_base_url("staging", "http://example.com")
    with pytest.raises(ProfileError, match="http:// or https://"):
        config.set_base_url("test", "ftp://example.com")


def test_production_profile_requires_explicit_base_url(tmp_path) -> None:
    with pytest.raises(ProfileError, match="WAREHOUSE_BASE_URL"):
        resolve_profile("prod", environ={}, config_path=tmp_path / "config.json")


def test_test_profile_requires_explicit_base_url(tmp_path) -> None:
    with pytest.raises(ProfileError, match="WAREHOUSE_BASE_URL"):
        resolve_profile("test", environ={}, config_path=tmp_path / "config.json")

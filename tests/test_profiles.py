from __future__ import annotations

import pytest

from intelli_warehouse_cli.profiles import ProfileError, resolve_profile


def test_profile_selection_priority_and_base_url_override() -> None:
    selected = resolve_profile(
        "dev",
        environ={
            "WAREHOUSE_PROFILE": "test",
            "WAREHOUSE_BASE_URL": "http://127.0.0.1:9000",
        },
    )
    assert selected.name == "dev"
    assert selected.base_url == "http://127.0.0.1:9000"

    from_environment = resolve_profile(None, environ={"WAREHOUSE_PROFILE": "test"})
    assert from_environment.name == "test"
    assert from_environment.base_url == "http://10.211.55.5:8000"

    default = resolve_profile(None, environ={})
    assert default.name == "dev"
    assert default.base_url == "http://127.0.0.1:8000"


def test_production_profile_requires_explicit_base_url() -> None:
    with pytest.raises(ProfileError, match="WAREHOUSE_BASE_URL"):
        resolve_profile("prod", environ={})

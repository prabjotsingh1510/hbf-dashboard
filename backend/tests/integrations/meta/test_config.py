"""Tests for MetaConfig — normalisation, validation, and the SDK config it builds."""

from __future__ import annotations

import pytest

from app.integrations.config import IntegrationConfig
from app.integrations.meta.config import MetaConfig
from tests.integrations.meta.conftest import build_config


def test_defaults_are_dry_run_and_tokenless() -> None:
    config = MetaConfig(_env_file=None)
    assert config.dry_run is True
    assert config.has_token is False
    assert config.account_id == "0"
    assert config.api_version == "v19.0"


@pytest.mark.parametrize("raw", ["act_1234567890", "1234567890", "  act_1234567890  "])
def test_account_id_is_normalised_to_bare_digits(raw: str) -> None:
    assert build_config(account_id=raw).account_id == "1234567890"


def test_account_edge_prefixes_act() -> None:
    assert build_config(account_id="1234567890").account_edge == "act_1234567890"


def test_base_url_carries_the_api_version() -> None:
    assert build_config(api_version="v20.0").base_url == "https://graph.facebook.com/v20.0"


@pytest.mark.parametrize("bad", ["19.0", "v19", "version19", "v-1.0", ""])
def test_api_version_must_look_like_a_graph_version(bad: str) -> None:
    with pytest.raises(ValueError, match="api_version"):
        build_config(api_version=bad)


def test_has_token_reflects_presence() -> None:
    assert build_config(access_token="x").has_token is True
    assert build_config(access_token=None).has_token is False


def test_app_id_and_secret_are_reserved_but_optional() -> None:
    config = build_config(app_id="111", app_secret="shh")
    assert config.app_id == "111"
    assert config.app_secret == "shh"
    # They are not used to build the SDK config (bearer token only in this milestone).
    assert "111" not in str(config.to_integration_config().default_headers)


def test_to_integration_config_is_the_sdk_shape() -> None:
    sdk = build_config().to_integration_config()
    assert isinstance(sdk, IntegrationConfig)
    assert sdk.base_url == "https://graph.facebook.com/v19.0"
    assert sdk.rate_limit.enabled is True
    assert 429 in sdk.retry.retry_status_codes
    assert sdk.user_agent == "dabble-analytics-meta/0.1"

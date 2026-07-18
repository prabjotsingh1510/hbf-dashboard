"""Tests for the Meta dry run, orchestrator, and verify CLI — the read path, zero writes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.integrations.meta import verify
from app.integrations.meta.dry_run import MOCK_FILES, DryRunner
from app.integrations.meta.exceptions import ConfigurationError, InvalidResponseError
from app.integrations.meta.health import HealthStatus
from app.integrations.meta.orchestrator import MetaOrchestrator
from tests.integrations.meta.conftest import build_config


# --------------------------------------------------------------------------- dry run
def test_dry_run_validates_every_bundled_resource() -> None:
    result = DryRunner(build_config()).run()

    assert set(result.records_by_resource) == {"campaigns", "adsets", "ads", "insights"}
    assert result.total_records() == 8  # 2 per resource in the fixtures
    assert result.metrics.pages == 4
    assert result.metrics.records_downloaded == 8
    assert result.metrics.bytes_downloaded > 0


def test_dry_run_makes_no_network_or_db_calls() -> None:
    """It only reads files. There is no client, no session — nothing to assert but the shape."""
    result = DryRunner(build_config()).run()
    assert result.health is None  # health is attached by the orchestrator, not the runner


def test_dry_run_bundled_files_all_exist() -> None:
    for filename in MOCK_FILES.values():
        assert (Path(verify.__file__).parent / "mock" / filename).exists()


def test_dry_run_rejects_missing_mock(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="Mock payload not found"):
        DryRunner(build_config(), mock_dir=tmp_path).run()


def test_dry_run_rejects_bad_json(tmp_path: Path) -> None:
    for filename in MOCK_FILES.values():
        (tmp_path / filename).write_text("{not json")
    with pytest.raises(InvalidResponseError, match="Invalid mock JSON"):
        DryRunner(build_config(), mock_dir=tmp_path).run()


def test_dry_run_rejects_wrong_envelope(tmp_path: Path) -> None:
    for filename in MOCK_FILES.values():
        (tmp_path / filename).write_text(json.dumps({"campaigns": []}))  # Shopify-style, wrong for Meta
    with pytest.raises(InvalidResponseError, match="missing the 'data' key"):
        DryRunner(build_config(), mock_dir=tmp_path).run()


def test_dry_run_result_to_dict() -> None:
    payload = DryRunner(build_config()).run().to_dict()
    assert payload["total_records"] == 8
    assert "metrics" in payload


# --------------------------------------------------------------------------- orchestrator
def test_orchestrator_validates_configuration() -> None:
    MetaOrchestrator(build_config(account_id="123")).validate_configuration()


def test_orchestrator_rejects_unconfigured_account() -> None:
    with pytest.raises(ConfigurationError, match="ad-account"):
        MetaOrchestrator(build_config(account_id="0")).validate_configuration()


def test_orchestrator_validate_authentication_reports_presence() -> None:
    assert MetaOrchestrator(build_config(access_token="t")).validate_authentication() is True
    assert MetaOrchestrator(build_config(access_token=None)).validate_authentication() is False


def test_orchestrator_validate_endpoints_includes_account_edge() -> None:
    paths = MetaOrchestrator(build_config(account_id="123")).validate_endpoints()
    assert set(paths) == {"campaigns", "adsets", "ads", "insights"}
    assert all("act_123" in p for p in paths.values())


def test_orchestrator_run_dry_attaches_health() -> None:
    result = MetaOrchestrator(build_config(account_id="123", access_token="t")).run_dry()
    assert result.total_records() == 8
    assert result.health is not None
    assert result.health.status is HealthStatus.HEALTHY


def test_orchestrator_run_dry_degraded_without_token() -> None:
    result = MetaOrchestrator(build_config(account_id="123", access_token=None)).run_dry()
    assert result.health is not None
    assert result.health.status is HealthStatus.DEGRADED


@pytest.mark.parametrize("method", ["run_full", "run_incremental", "resume"])
def test_orchestrator_reserved_methods_raise(method: str) -> None:
    orchestrator = MetaOrchestrator(build_config(account_id="123"))
    with pytest.raises(NotImplementedError):
        getattr(orchestrator, method)()


# --------------------------------------------------------------------------- verify CLI
def test_verify_cli_incomplete_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verify, "MetaConfig", lambda: build_config(account_id="123", access_token=None))
    assert verify.main([]) == 1  # degraded -> not ready -> exit 1


def test_verify_cli_success_when_healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        verify, "MetaConfig", lambda: build_config(account_id="123", access_token="t", dry_run=True)
    )
    assert verify.main([]) == 0


def test_verify_cli_fails_on_bad_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verify, "MetaConfig", lambda: build_config(account_id="0"))
    assert verify.main([]) == 1  # configuration check fails -> exit 1


def test_verify_cli_dry_run_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        verify, "MetaConfig", lambda: build_config(account_id="123", access_token="t", dry_run=True)
    )
    assert verify.main(["--dry-run"]) == 0


def test_verify_cli_dry_run_incomplete_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verify, "MetaConfig", lambda: build_config(account_id="123", access_token=None))
    assert verify.main(["--dry-run"]) == 1

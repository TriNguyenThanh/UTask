"""Shared AI–Work credential and caller isolation at both HTTP boundaries."""

import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from common.permissions import service_key_allowed, work_caller_keys

pytestmark = pytest.mark.unit
AI_KEY = "a" * 40
INTEGRATION_KEY = "i" * 40


@pytest.fixture
def caller_settings(settings):
    settings.AI_WORK_SERVICE_KEY = AI_KEY
    settings.WORK_SERVICE_KEYS = {"integration": [INTEGRATION_KEY]}
    settings.INTEGRATION_WORK_SERVICE_KEYS = []
    settings.WORK_INTEGRATION_SERVICE_KEY = ""
    return settings


def test_shared_ai_key_authenticates_only_ai(caller_settings):
    headers = {"X-Service-Key": AI_KEY}
    assert service_key_allowed(SimpleNamespace(headers=headers), "ai")
    assert not service_key_allowed(SimpleNamespace(headers=headers), "integration")


@pytest.mark.parametrize("key", ["", "short", "a" * 4097, "é" * 40, " a" * 20, "a" * 39 + "\n"])
def test_invalid_ai_key_denies_inbound_and_prevents_outbound(caller_settings, monkeypatch, key):
    caller_settings.AI_WORK_SERVICE_KEY = key
    caller_settings.WORK_SERVICE_KEYS["ai"] = [AI_KEY]
    assert not service_key_allowed(SimpleNamespace(headers={"X-Service-Key": AI_KEY}), "ai")


def test_legacy_ai_map_cannot_authenticate(caller_settings):
    caller_settings.WORK_SERVICE_KEYS["ai"] = ["l" * 40]
    assert work_caller_keys("ai") == (AI_KEY,)
    assert not service_key_allowed(SimpleNamespace(headers={"X-Service-Key": "l" * 40}), "ai")


@pytest.mark.parametrize("destination", ["inbound", "outbound"])
def test_ai_key_shared_with_integration_closes_both_callers(caller_settings, destination):
    if destination == "inbound":
        caller_settings.WORK_SERVICE_KEYS["integration"] = [AI_KEY]
    else:
        caller_settings.WORK_INTEGRATION_SERVICE_KEY = AI_KEY
    assert work_caller_keys("ai") == ()
    assert work_caller_keys("integration") == ()


def test_legacy_outbound_environment_does_not_supply_ai_key(monkeypatch):
    monkeypatch.delenv("AI_WORK_SERVICE_KEY", raising=False)
    monkeypatch.setenv("WORK_AI_SERVICE_KEY", AI_KEY)
    path = Path(__file__).resolve().parents[3] / "config/settings/base.py"
    loaded = runpy.run_path(str(path))
    assert loaded["AI_WORK_SERVICE_KEY"] == ""
    assert "WORK_AI_SERVICE_KEY" not in loaded
    monkeypatch.setenv("AI_WORK_SERVICE_KEY", AI_KEY)
    assert runpy.run_path(str(path))["AI_WORK_SERVICE_KEY"] == AI_KEY

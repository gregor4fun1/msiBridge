"""Tests for the 'init failed' degraded state: all /led/* must return 503."""
import pytest
from fastapi.testclient import TestClient

from msi_bridge.main import create_app
from msi_bridge.sdk import controller as ctrl_module
from msi_bridge.sdk.controller import MysticLightController
from tests.sdk.fakes import FakeBackend


def _broken_backend():
    """A FakeBackend whose initialize() raises RuntimeError."""
    backend = FakeBackend(board_pid=0x7D93)
    backend.force_error("initialize", RuntimeError("hardware not found"))
    return backend


@pytest.fixture
def degraded_client(monkeypatch):
    broken = _broken_backend()
    monkeypatch.setattr(ctrl_module, "NativeHidBackend",
                        lambda board_pid=None: broken)
    app = create_app(controller_factory=lambda: MysticLightController(board_pid=0x7D93))
    with TestClient(app) as c:
        yield c


def test_healthz_reports_degraded(degraded_client):
    r = degraded_client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded"
    assert body["sdk_initialized"] is False
    assert body["error"] is not None


def test_devices_returns_empty_inventory(degraded_client):
    r = degraded_client.get("/devices")
    assert r.status_code == 200
    body = r.json()
    assert body["initialized"] is False
    assert body["init_error"] is not None
    assert body["areas"] == []


def test_post_color_returns_503(degraded_client):
    r = degraded_client.post("/led/color", json={
        "type": "MSI_MB", "index": 0, "r": 0, "g": 0, "b": 0,
    })
    assert r.status_code == 503
    body = r.json()
    assert body["code"] == "MLAPI_NOT_INITIALIZED"


def test_post_style_returns_503(degraded_client):
    r = degraded_client.post("/led/style", json={
        "type": "MSI_MB", "index": 0, "style": "NoAnimation",
    })
    assert r.status_code == 503


def test_get_led_state_returns_503(degraded_client):
    r = degraded_client.get("/led/state", params={"type": "MSI_MB", "index": 0})
    assert r.status_code == 503

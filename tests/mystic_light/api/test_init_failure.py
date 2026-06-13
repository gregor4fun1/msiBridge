"""Tests for the 'init failed' degraded state: all /mystic-light/* must return 503."""
import pytest
from fastapi.testclient import TestClient

from msi_bridge.main import create_app
from msi_bridge.mystic_light.sdk import controller as ctrl_module
from msi_bridge.mystic_light.sdk.controller import MysticLightController
from tests.mystic_light.sdk.fake_backend import FakeBackend


@pytest.fixture
def degraded_client(monkeypatch):
    fake = FakeBackend()
    fake.force_degraded("hardware not found")
    monkeypatch.setattr(ctrl_module, "RegistryBackend", lambda **kw: fake)
    app = create_app(controller_factory=lambda: MysticLightController())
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
    r = degraded_client.get("/mystic-light/devices")
    assert r.status_code == 200
    body = r.json()
    assert body["initialized"] is False
    assert body["init_error"] is not None
    assert body["areas"] == []


def test_post_color_returns_503(degraded_client):
    r = degraded_client.post("/mystic-light/color", json={
        "type": "MSI_MB", "index": 0, "r": 0, "g": 0, "b": 0,
    })
    assert r.status_code == 503
    body = r.json()
    assert body["code"] == "MLAPI_NOT_INITIALIZED"


def test_post_style_returns_503(degraded_client):
    r = degraded_client.post("/mystic-light/style", json={
        "type": "MSI_MB", "index": 0, "style": "NoAnimation",
    })
    assert r.status_code == 503


def test_get_led_state_returns_503(degraded_client):
    r = degraded_client.get("/mystic-light/state", params={"type": "MSI_MB", "index": 0})
    assert r.status_code == 503

"""Tests for the 'init failed' degraded state: all /led/* must return 503."""
from fastapi.testclient import TestClient
import pytest

from msi_bridge.main import create_app
from msi_bridge.sdk.controller import MysticLightController
from tests.fakes.mlapi_dll import AreaSpec, FakeMlapiDll


def _broken_dll():
    """A FakeMlapiDll that fails MLAPI_Initialize."""
    dll = FakeMlapiDll([AreaSpec(type="MSI_MB", led_count=0, areas=[])])
    dll.force_error("MLAPI_Initialize", -3)  # MLAPI_NO_IMPLEMENTED
    return dll


@pytest.fixture
def degraded_client():
    dll = _broken_dll()
    app = create_app(controller_factory=lambda: MysticLightController(
        dll_path=None, dll_override=dll,
    ))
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
        "type": "MSI_MB", "index": 0, "style": "Static",
    })
    assert r.status_code == 503


def test_get_led_state_returns_503(degraded_client):
    r = degraded_client.get("/led/state", params={"type": "MSI_MB", "index": 0})
    assert r.status_code == 503

from fastapi.testclient import TestClient

from msi_bridge import main as main_module
from msi_bridge.mystic_light.sdk import controller as ctrl_module
from msi_bridge.mystic_light.sdk.controller import MysticLightController


def _app(monkeypatch, fake_backend, ui_enabled):
    monkeypatch.setattr(ctrl_module, "RegistryBackend", lambda **kw: fake_backend)
    monkeypatch.setattr(main_module.settings, "ui_enabled", ui_enabled)
    return main_module.create_app(controller_factory=lambda: MysticLightController())


def test_ui_served_when_enabled(monkeypatch, fake_backend):
    with TestClient(_app(monkeypatch, fake_backend, True)) as c:
        r = c.get("/")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert c.get("/healthz").status_code == 200


def test_ui_404_when_disabled(monkeypatch, fake_backend):
    with TestClient(_app(monkeypatch, fake_backend, False)) as c:
        assert c.get("/").status_code == 404      # UI not mounted
        assert c.get("/healthz").status_code == 200   # API unaffected
        assert c.get("/mystic-light/devices").status_code == 200

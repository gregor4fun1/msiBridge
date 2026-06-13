"""Fixtures for HTTP/WS tests using FastAPI TestClient + FakeBackend."""
import pytest
from fastapi.testclient import TestClient

from msi_bridge.main import create_app
from msi_bridge.mystic_light.sdk import controller as ctrl_module
from msi_bridge.mystic_light.sdk.controller import MysticLightController
from tests.mystic_light.sdk.fake_backend import FakeBackend


@pytest.fixture
def fake_backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def app_with_fake(monkeypatch, fake_backend):
    monkeypatch.setattr(ctrl_module, "RegistryBackend", lambda **kw: fake_backend)
    return create_app(controller_factory=lambda: MysticLightController())


@pytest.fixture
def client(app_with_fake):
    with TestClient(app_with_fake) as c:
        yield c


def wait_for(predicate, timeout: float = 2.0, interval: float = 0.02):
    """Poll predicate() until truthy or timeout (the pacer applies async)."""
    import time
    end = time.time() + timeout
    while time.time() < end:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return predicate()

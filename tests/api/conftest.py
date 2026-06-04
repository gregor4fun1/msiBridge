"""Fixtures for HTTP/WS tests using FastAPI TestClient + FakeBackend."""
import pytest
from fastapi.testclient import TestClient

from msi_bridge.main import create_app
from msi_bridge.sdk import controller as ctrl_module
from msi_bridge.sdk.controller import MysticLightController
from tests.sdk.fakes import FakeBackend


@pytest.fixture
def fake_backend() -> FakeBackend:
    return FakeBackend(board_pid=0x7D93)


@pytest.fixture
def app_with_fake(monkeypatch, fake_backend):
    """A FastAPI app whose controller's NativeHidBackend is replaced by FakeBackend."""
    monkeypatch.setattr(ctrl_module, "NativeHidBackend",
                        lambda board_pid=None: fake_backend)
    return create_app(controller_factory=lambda: MysticLightController(board_pid=0x7D93))


@pytest.fixture
def client(app_with_fake):
    with TestClient(app_with_fake) as c:
        yield c

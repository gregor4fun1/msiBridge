"""Fixtures for HTTP/WS tests using FastAPI TestClient + FakeMlapiDll."""
import pytest
from fastapi.testclient import TestClient

from msi_bridge.main import create_app
from msi_bridge.sdk.controller import MysticLightController


@pytest.fixture
def app_with_fake(fake_dll):
    """A FastAPI app whose controller wraps the FakeMlapiDll."""
    app = create_app(controller_factory=lambda: MysticLightController(
        dll_path=None, dll_override=fake_dll,
    ))
    return app


@pytest.fixture
def client(app_with_fake):
    with TestClient(app_with_fake) as c:
        yield c

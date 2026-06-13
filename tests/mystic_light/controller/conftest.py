import pytest

from msi_bridge.mystic_light.sdk.controller import MysticLightController
from tests.mystic_light.sdk.fake_backend import FakeBackend


@pytest.fixture
def fake_backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
async def controller(fake_backend, monkeypatch):
    from msi_bridge.mystic_light.sdk import controller as ctrl_module
    monkeypatch.setattr(ctrl_module, "RegistryBackend", lambda **kw: fake_backend)
    c = MysticLightController()
    await c.initialize()
    yield c
    await c.release()

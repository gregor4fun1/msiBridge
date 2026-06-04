import pytest

from msi_bridge.sdk.controller import MysticLightController
from tests.sdk.fakes import FakeBackend


@pytest.fixture
def fake_backend() -> FakeBackend:
    return FakeBackend(board_pid=0x7D93)


@pytest.fixture
async def controller(fake_backend, monkeypatch):
    from msi_bridge.sdk import controller as ctrl_module

    monkeypatch.setattr(
        ctrl_module,
        "NativeHidBackend",
        lambda board_pid=None: fake_backend,
    )
    c = MysticLightController(board_pid=0x7D93)
    await c.initialize()
    yield c
    await c.release()

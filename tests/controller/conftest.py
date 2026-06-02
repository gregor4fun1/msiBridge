import pytest

from msi_bridge.sdk.controller import MysticLightController


@pytest.fixture
async def controller(fake_dll):
    ctrl = MysticLightController(dll_path=None, dll_override=fake_dll)
    await ctrl.initialize()
    yield ctrl
    await ctrl.release()

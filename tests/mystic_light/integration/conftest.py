import pytest

from msi_bridge.mystic_light.sdk.controller import MysticLightController


@pytest.fixture
async def real_controller():
    ctrl = MysticLightController(wait_timeout_s=10.0)
    await ctrl.initialize()
    if not ctrl.initialized:
        await ctrl.release()
        pytest.skip(f"MSI Center / registry path not available: {ctrl.init_error}")
    yield ctrl
    await ctrl.release()

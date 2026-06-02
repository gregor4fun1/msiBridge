import os
from pathlib import Path

import pytest

from msi_bridge.sdk.controller import MysticLightController


@pytest.fixture
async def real_controller():
    dll = Path(os.environ.get(
        "MSI_BRIDGE_DLL_PATH",
        "./sdk/MysticLight_SDK_x64.dll",
    )).resolve()
    if not dll.exists():
        pytest.skip(f"DLL not found at {dll}")
    ctrl = MysticLightController(dll_path=dll)
    await ctrl.initialize()
    if not ctrl.initialized:
        await ctrl.release()
        pytest.skip(f"SDK init failed: {ctrl.init_error}")
    yield ctrl
    await ctrl.release()

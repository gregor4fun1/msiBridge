import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_style_persists_and_updates_cache(controller, fake_dll):
    await controller.set_style("MSI_MB", 0, "Breathing")
    assert fake_dll.current_style[("MSI_MB", 0)] == "Breathing"
    # Internal cache also reflects the explicit choice
    assert controller._style_cache[("MSI_MB", 0)] == "Breathing"


async def test_set_style_unknown_area_raises_404_style(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_VGA", 0, "Breathing")
    assert ei.value.code == -102  # MLAPI_DEVICE_NOT_FOUND


async def test_set_style_unsupported_raises_409_style(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_MB", 0, "ThisStyleDoesNotExist")
    assert ei.value.code == -103  # MLAPI_NOT_SUPPORTED

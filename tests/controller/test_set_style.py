import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_style_writes_mode_int_for_style_name(controller, fake_backend):
    # MS-7D93 area index 2 = "JRGB1" -> offset [0x01]
    fake_backend.calls.clear()
    await controller.set_style("MSI_MB", 2, "Breathing")  # mode 2
    calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(calls) == 1
    _, area, mode, *_ = calls[0]
    assert area == [0x01]
    assert mode == 2  # Breathing


async def test_set_style_persists_in_state_for_subsequent_apply(controller, fake_backend):
    # After set_style, the cached mode should be carried into the next set_brightness.
    await controller.set_style("MSI_MB", 2, "Flashing")  # mode 3
    fake_backend.calls.clear()
    await controller.set_brightness("MSI_MB", 2, 5)
    calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(calls) == 1
    assert calls[0][2] == 3  # Flashing mode preserved


async def test_set_style_unknown_area_raises_404_style(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_VGA", 0, "Breathing")
    assert ei.value.code == -102  # MLAPI_DEVICE_NOT_FOUND


async def test_set_style_unsupported_raises_409_style(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_MB", 2, "ThisStyleDoesNotExist")
    assert ei.value.code == -103  # MLAPI_NOT_SUPPORTED

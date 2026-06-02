import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_frame_ensures_per_led_style_then_calls_sync(controller, fake_dll):
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    await controller.set_per_led_frame("MSI_MB", 0, colors)
    fn_names = [c[0] for c in fake_dll.calls]
    assert "MLAPI_SetLedStyle" in fn_names
    assert "MLAPI_SetLedColorsSync" in fn_names
    # Style was Direct All Sync
    style_calls = [c for c in fake_dll.calls if c[0] == "MLAPI_SetLedStyle"]
    assert style_calls[-1][3] == "Direct All Sync"


async def test_frame_rejects_mismatched_length(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_per_led_frame("MSI_MB", 0, [(1, 1, 1)])  # area has 3 LEDs
    assert ei.value.code == -101  # MLAPI_INVALID_ARGUMENT


async def test_frame_rejects_unsupported_area(controller, fake_dll):
    # Area 1's per_led_style is "Direct Lighting Control" → supported, but
    # FakeMlapiDll only marshals MLAPI_SetLedColorsSync for areas with
    # per_led_style == "Direct All Sync". The controller falls back when
    # per_led_style is missing. Force it missing:
    area1 = controller._area_index[("MSI_MB", 1)]
    object.__setattr__(area1, "per_led_style", None)
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_per_led_frame("MSI_MB", 1, [(0, 0, 0)])
    assert ei.value.code == -103


async def test_frame_unknown_area_raises(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_per_led_frame("MSI_VGA", 0, [(0, 0, 0)])
    assert ei.value.code == -102

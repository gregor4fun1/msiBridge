import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_brightness_propagates_through_to_set_area(controller, fake_backend):
    await controller.set_color("MSI_MB", 2, 200, 100, 50)  # initial colour
    fake_backend.calls.clear()
    await controller.set_brightness("MSI_MB", 2, 5)
    calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(calls) == 1
    _, _area, _mode, r, g, b, brightness, *_ = calls[0]
    assert brightness == 5
    assert (r, g, b) == (200, 100, 50)


async def test_speed_propagates_through_to_set_area(controller, fake_backend):
    await controller.set_color("MSI_MB", 2, 1, 2, 3)
    fake_backend.calls.clear()
    await controller.set_speed("MSI_MB", 2, 2)
    calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(calls) == 1
    _, _area, _mode, _r, _g, _b, _brightness, speed, _cs = calls[0]
    assert speed == 2


async def test_brightness_out_of_range_raises(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_brightness("MSI_MB", 2, 99)
    assert ei.value.code == -101


async def test_speed_out_of_range_raises(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_speed("MSI_MB", 2, 99)
    assert ei.value.code == -101


async def test_get_state_after_color_set(controller):
    await controller.set_color("MSI_MB", 2, 99, 88, 77)
    state = await controller.get_state("MSI_MB", 2)
    assert state.color.r == 99 and state.color.g == 88 and state.color.b == 77
    assert state.style == "NoAnimation"


async def test_get_state_unknown_area_raises(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.get_state("MSI_VGA", 0)
    assert ei.value.code == -102

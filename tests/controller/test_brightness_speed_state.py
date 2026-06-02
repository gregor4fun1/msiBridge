import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_brightness(controller, fake_dll):
    await controller.set_brightness("MSI_MB", 0, 7)
    assert fake_dll.current_bright[("MSI_MB", 0)] == 7


async def test_set_brightness_unsupported_area_raises(controller):
    # Area 1 has max_bright=0
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_brightness("MSI_MB", 1, 0)
    assert ei.value.code == -103


async def test_set_speed(controller, fake_dll):
    await controller.set_speed("MSI_MB", 0, 3)
    assert fake_dll.current_speed[("MSI_MB", 0)] == 3


async def test_get_state_after_color_set(controller):
    await controller.set_color("MSI_MB", 0, 99, 88, 77)
    state = await controller.get_state("MSI_MB", 0)
    assert state.color.r == 99 and state.color.g == 88 and state.color.b == 77
    assert state.style == "No animation"
    assert state.brightness == 0  # default in fake; set 0 since untouched
    assert state.speed == 0


async def test_get_state_unsupported_brightness_returns_none(controller):
    state = await controller.get_state("MSI_MB", 1)
    assert state.brightness is None
    assert state.speed is None

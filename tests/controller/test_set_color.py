import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_color_writes_NoAnimation_with_user_rgb(controller, fake_backend):
    # MS-7D93 area index 2 = "JRGB1" -> offset [0x01]
    fake_backend.calls.clear()
    await controller.set_color("MSI_MB", 2, 0, 0, 255)
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) == 1
    _, area, mode, r, g, b, _brightness, _speed, cs = set_area_calls[0]
    assert area == [0x01]
    assert mode == 1  # NoAnimation
    assert (r, g, b) == (0, 0, 255)
    assert cs == 1  # UserDefined


async def test_set_color_repeated_calls_emit_one_set_area_each(controller, fake_backend):
    fake_backend.calls.clear()
    await controller.set_color("MSI_MB", 2, 1, 1, 1)
    await controller.set_color("MSI_MB", 2, 2, 2, 2)
    await controller.set_color("MSI_MB", 2, 3, 3, 3)
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) == 3
    # Each commit is the full state, so every call carries the new RGB.
    rgbs = [(c[3], c[4], c[5]) for c in set_area_calls]
    assert rgbs == [(1, 1, 1), (2, 2, 2), (3, 3, 3)]
    # And mode stays at NoAnimation across repeats.
    assert all(c[2] == 1 for c in set_area_calls)


async def test_set_style_then_set_color_returns_mode_to_NoAnimation(controller, fake_backend):
    await controller.set_style("MSI_MB", 2, "Breathing")
    fake_backend.calls.clear()
    await controller.set_color("MSI_MB", 2, 20, 20, 20)
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) == 1
    assert set_area_calls[0][2] == 1  # NoAnimation


async def test_set_color_pch_writes_all_four_offsets_in_one_call(controller, fake_backend):
    # MS-7D93 area index 0 = "PCH" -> [0x54, 0x5E, 0x68, 0x72]
    fake_backend.calls.clear()
    await controller.set_color("MSI_MB", 0, 255, 0, 0)
    set_area_calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(set_area_calls) == 1
    _, area, *_ = set_area_calls[0]
    assert area == [0x54, 0x5E, 0x68, 0x72]


async def test_set_color_unknown_area_raises(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_color("MSI_VGA", 0, 1, 2, 3)
    assert ei.value.code == -102

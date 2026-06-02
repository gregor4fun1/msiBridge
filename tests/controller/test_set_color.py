import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_color_auto_sets_static_style_then_color(controller, fake_dll):
    await controller.set_color("MSI_MB", 0, 200, 100, 50)
    styles = [c for c in fake_dll.calls if c[0] == "MLAPI_SetLedStyle"]
    colors = [c for c in fake_dll.calls if c[0] == "MLAPI_SetLedColor"]
    # SetLedStyle was called before SetLedColor:
    last_style_idx = fake_dll.calls.index(styles[-1])
    first_color_idx = fake_dll.calls.index(colors[0])
    assert last_style_idx < first_color_idx
    assert styles[-1] == ("MLAPI_SetLedStyle", "MSI_MB", 0, "No animation")
    assert fake_dll.current_color[("MSI_MB", 0)] == (200, 100, 50)


async def test_repeated_color_does_not_repeat_style_switch(controller, fake_dll):
    await controller.set_color("MSI_MB", 0, 1, 1, 1)
    await controller.set_color("MSI_MB", 0, 2, 2, 2)
    await controller.set_color("MSI_MB", 0, 3, 3, 3)
    n_styles = sum(1 for c in fake_dll.calls if c[0] == "MLAPI_SetLedStyle")
    n_colors = sum(1 for c in fake_dll.calls if c[0] == "MLAPI_SetLedColor")
    assert n_styles == 1
    assert n_colors == 3


async def test_set_color_fails_if_no_static_style(controller):
    # Area 1 is "Static" + "Direct Lighting Control"; "Static" matches.
    # To test "no static at all", we monkey-patch the area:
    area1 = controller._area_index[("MSI_MB", 1)]
    object.__setattr__(area1, "static_style", None)
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_color("MSI_MB", 1, 0, 0, 0)
    assert ei.value.code == -103


async def test_set_style_invalidates_color_auto_switch_on_next_color(controller, fake_dll):
    await controller.set_color("MSI_MB", 0, 10, 10, 10)
    # User explicitly switches to Breathing
    await controller.set_style("MSI_MB", 0, "Breathing")
    # Next color must re-set the static style
    fake_dll.calls.clear()
    await controller.set_color("MSI_MB", 0, 20, 20, 20)
    styles = [c for c in fake_dll.calls if c[0] == "MLAPI_SetLedStyle"]
    assert len(styles) == 1
    assert styles[0][3] == "No animation"


async def test_set_color_unknown_area_raises(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_color("MSI_VGA", 0, 1, 2, 3)
    assert ei.value.code == -102

import pytest

from msi_bridge.mystic_light.errors import MLAPIStatusError


async def test_set_color_enqueues_then_drain_applies_static_rgb(controller, fake_backend):
    fake_backend.calls.clear()
    await controller.set_color("MSI_MB", 0, 0, 0, 255)
    assert [c for c in fake_backend.calls if c[0] == "apply_bulk"] == []
    assert controller.pending == 1
    await controller._drain_pending()
    bulk = [c for c in fake_backend.calls if c[0] == "apply_bulk"]
    assert len(bulk) == 1 and bulk[0][1] == (("MSI_MB", 0),)
    live = {(a.type, a.index): a for a in await controller.read_live_state()}
    pch = live[("MSI_MB", 0)]
    assert pch.mode_index == 7 and (pch.color.r, pch.color.g, pch.color.b) == (0, 0, 255)


async def test_rapid_same_area_coalesces_to_latest(controller, fake_backend):
    await controller.set_color("MSI_MB", 0, 1, 1, 1)
    await controller.set_color("MSI_MB", 0, 2, 2, 2)
    await controller.set_color("MSI_MB", 0, 9, 9, 9)
    assert controller.pending == 1
    fake_backend.calls.clear()
    await controller._drain_pending()
    bulk = [c for c in fake_backend.calls if c[0] == "apply_bulk"]
    assert len(bulk) == 1
    pch = {(a.type, a.index): a for a in await controller.read_live_state()}[("MSI_MB", 0)]
    assert (pch.color.r, pch.color.g, pch.color.b) == (9, 9, 9)


async def test_rapid_different_areas_batch_into_one_apply(controller, fake_backend):
    await controller.set_color("MSI_MB", 0, 1, 0, 0)
    await controller.set_color("MSI_VGA", 0, 0, 0, 1)
    assert controller.pending == 2
    fake_backend.calls.clear()
    await controller._drain_pending()
    bulk = [c for c in fake_backend.calls if c[0] == "apply_bulk"]
    assert len(bulk) == 1
    assert set(bulk[0][1]) == {("MSI_MB", 0), ("MSI_VGA", 0)}


async def test_set_color_unknown_area_raises_sync(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_color("MSI_FAN", 0, 1, 2, 3)
    assert ei.value.code == -102
    assert controller.pending == 0

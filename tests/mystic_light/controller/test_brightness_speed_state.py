import pytest

from msi_bridge.mystic_light.errors import MLAPIStatusError


async def test_set_brightness_enqueues_and_applies(controller):
    await controller.set_brightness("MSI_MB", 0, 3)
    await controller._drain_pending()
    live = {(a.type, a.index): a for a in await controller.read_live_state()}
    assert live[("MSI_MB", 0)].brightness == 3


async def test_set_brightness_on_ram_rejected(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_brightness("MSI_DRAM", 0, 1)
    assert ei.value.code == -101


async def test_set_speed_out_of_range_rejected(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_speed("MSI_MB", 0, 99)
    assert ei.value.code == -101


async def test_get_state_reads_back_color_after_drain(controller):
    await controller.set_color("MSI_MB", 0, 5, 6, 7)
    await controller._drain_pending()
    st = await controller.get_state("MSI_MB", 0)
    assert (st.color.r, st.color.g, st.color.b) == (5, 6, 7)

import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_brightness_ok(controller, fake_backend):
    fake_backend.calls.clear()
    await controller.set_brightness("MSI_MB", 0, 3)
    _, key, _mi, _r, _g, _b, brightness, _sp = \
        [c for c in fake_backend.calls if c[0] == "set_area"][0]
    assert brightness == 3


async def test_set_brightness_on_ram_rejected(controller):
    # RAM (MSI_DRAM) has max_bright == 0.
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_brightness("MSI_DRAM", 0, 1)
    assert ei.value.code == -101


async def test_set_speed_out_of_range_rejected(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_speed("MSI_MB", 0, 99)
    assert ei.value.code == -101


async def test_get_state_reads_back_color(controller):
    await controller.set_color("MSI_MB", 0, 5, 6, 7)
    st = await controller.get_state("MSI_MB", 0)
    assert st.color.r == 5 and st.color.g == 6 and st.color.b == 7

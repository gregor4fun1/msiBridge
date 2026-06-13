import pytest


@pytest.mark.integration
async def test_initialize_finds_mb_gpu_ram(real_controller):
    types = {a.type for a in real_controller.areas}
    assert "MSI_MB" in types


@pytest.mark.integration
async def test_set_color_and_read_back_round_trip(real_controller):
    area = next((a for a in real_controller.areas
                 if a.type == "MSI_MB" and a.static_mode_index is not None), None)
    if area is None:
        pytest.skip("no mainboard area with a static mode")
    await real_controller.set_color(area.type, area.index, 200, 50, 100)
    state = await real_controller.get_state(area.type, area.index)
    assert (state.color.r, state.color.g, state.color.b) == (200, 50, 100)

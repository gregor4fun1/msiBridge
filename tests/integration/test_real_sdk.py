import pytest


@pytest.mark.integration
async def test_initialize_finds_at_least_one_area(real_controller):
    assert len(real_controller.areas) >= 1


@pytest.mark.integration
async def test_set_color_and_read_back_round_trip(real_controller):
    if not real_controller.areas:
        pytest.skip("no areas")
    area = next((a for a in real_controller.areas if a.static_style), None)
    if area is None:
        pytest.skip("no area supports a static style")
    await real_controller.set_color(area.type, area.index, 200, 50, 100)
    state = await real_controller.get_state(area.type, area.index)
    assert (state.color.r, state.color.g, state.color.b) == (200, 50, 100)

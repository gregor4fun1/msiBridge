import pytest

from msi_bridge.mystic_light.errors import MLAPIStatusError


async def test_set_style_enqueues_mode_index(controller, fake_backend):
    await controller.set_style("MSI_MB", 0, "Breathing")   # MB index 5
    await controller._drain_pending()
    live = {(a.type, a.index): a for a in await controller.read_live_state()}
    assert live[("MSI_MB", 0)].mode_index == 5


async def test_set_style_unknown_area_raises_404(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_FAN", 0, "Breathing")
    assert ei.value.code == -102


async def test_set_style_unsupported_raises_409(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_MB", 0, "ThisStyleDoesNotExist")
    assert ei.value.code == -103

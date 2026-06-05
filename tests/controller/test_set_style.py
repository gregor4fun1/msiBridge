import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_style_writes_mode_index(controller, fake_backend):
    fake_backend.calls.clear()
    await controller.set_style("MSI_MB", 0, "Breathing")   # MB index 5
    calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(calls) == 1
    _, key, mode_index, *_ = calls[0]
    assert key == ("MSI_MB", 0)
    assert mode_index == 5


async def test_set_style_unknown_area_raises_404(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_FAN", 0, "Breathing")
    assert ei.value.code == -102


async def test_set_style_unsupported_raises_409(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_MB", 0, "ThisStyleDoesNotExist")
    assert ei.value.code == -103

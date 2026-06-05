import pytest

from msi_bridge.errors import MLAPIStatusError


async def test_set_color_writes_static_mode_with_rgb(controller, fake_backend):
    fake_backend.calls.clear()
    await controller.set_color("MSI_MB", 0, 0, 0, 255)
    calls = [c for c in fake_backend.calls if c[0] == "set_area"]
    assert len(calls) == 1
    _, key, mode_index, r, g, b, _br, _sp = calls[0]
    assert key == ("MSI_MB", 0)
    assert mode_index == 7        # PCH static index (NoAnimation)
    assert (r, g, b) == (0, 0, 255)


async def test_set_color_gpu_uses_its_static_index(controller, fake_backend):
    fake_backend.calls.clear()
    await controller.set_color("MSI_VGA", 0, 10, 20, 30)
    _, key, mode_index, *_ = [c for c in fake_backend.calls if c[0] == "set_area"][0]
    assert key == ("MSI_VGA", 0)
    assert mode_index == 12       # GPU static index


async def test_set_color_unknown_area_raises(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_color("MSI_FAN", 0, 1, 2, 3)
    assert ei.value.code == -102

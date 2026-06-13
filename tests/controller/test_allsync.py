import pytest

from msi_bridge.mystic_light.errors import MLAPIStatusError


async def test_set_allsync_delegates(controller, fake_backend):
    await controller.set_allsync(["MSI_MB", "MSI_DRAM"], "Breath", {"color": [255, 0, 255]})
    assert ("set_allsync", ("MSI_MB", "MSI_DRAM"), "Breath",
            {"color": [255, 0, 255]}) in fake_backend.calls


async def test_get_allsync_returns_state(controller):
    await controller.set_allsync(["MSI_MB"], "Steady", {"color": [1, 2, 3]})
    st = await controller.get_allsync()
    assert st.devices == ["MSI_MB"] and st.mode == "Steady"


async def test_disable_allsync_delegates(controller, fake_backend):
    await controller.disable_allsync()
    assert ("disable_allsync",) in fake_backend.calls


async def test_set_allsync_unknown_mode_rejected(controller, fake_backend):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_allsync(["MSI_MB"], "Nope", {})
    assert ei.value.code == -101                     # MLAPI_INVALID_ARGUMENT -> 422
    assert not any(c[0] == "set_allsync" for c in fake_backend.calls)  # not delegated


async def test_set_allsync_unknown_device_rejected(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_allsync(["MSI_NOPE"], "Steady", {"color": [1, 2, 3]})
    assert ei.value.code == -101


async def test_set_allsync_bad_param_rejected(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_allsync(["MSI_MB"], "Steady", {"color": [256, 0, 0]})
    assert ei.value.code == -101


async def test_set_allsync_wrong_param_for_mode_rejected(controller, fake_backend):
    # cpu_temp is not a Steady param -> 422, not silently dropped.
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_allsync(["MSI_MB"], "Steady",
                                     {"cpu_temp": {"colors": [[0, 0, 0]] * 3,
                                                   "thresholds": [50, 70, 90]}})
    assert ei.value.code == -101
    assert not any(c[0] == "set_allsync" for c in fake_backend.calls)


async def test_set_allsync_param_on_no_param_mode_rejected(controller):
    # Off/Wave/ColorCycle take no param -> any params key is 422.
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_allsync(["MSI_MB"], "Off", {"color": [1, 2, 3]})
    assert ei.value.code == -101

import pytest

from msi_bridge.mystic_light.errors import MLAPIStatusError


async def test_set_style_with_params_enqueues_extra(controller, fake_backend):
    await controller.set_style("MSI_VGA", 0, "Wave", params={"direction": 1})
    await controller._drain_pending()
    call = [c for c in fake_backend.calls if c[0] == "apply_bulk"][-1]
    assert call[2] == {"VGA DIRECTION": "1"}            # extra dict


async def test_set_style_bad_param_raises_invalid_argument(controller):
    with pytest.raises(MLAPIStatusError) as ei:
        await controller.set_style("MSI_VGA", 0, "Wave", params={"direction": 5})
    assert ei.value.code == -101                         # MLAPI_INVALID_ARGUMENT
    assert controller.pending == 0                       # nothing enqueued


async def test_apply_bulk_params_need_mode(controller):
    failures = await controller.apply_bulk(
        [{"type": "MSI_VGA", "index": 0, "params": {"direction": 1}}])
    assert failures and failures[0]["code"] == "PARAMS_NEED_MODE"


async def test_apply_bulk_param_invalid(controller):
    failures = await controller.apply_bulk(
        [{"type": "MSI_VGA", "index": 0, "mode": "Wave",
          "params": {"direction": 9}}])
    assert failures and failures[0]["code"] == "PARAM_INVALID"


async def test_params_merge_partial(controller, fake_backend):
    await controller.set_style("MSI_MB", 4, "Rainbow", params={"cycle_number": 30})
    await controller.set_style("MSI_MB", 4, "Rainbow", params={"cycle_number": 40})
    await controller._drain_pending()
    call = [c for c in fake_backend.calls if c[0] == "apply_bulk"][-1]
    assert call[2]["JRAINBOW2_CycleNumber"] == "40"      # latest wins


async def test_read_live_state_exposes_params(controller, fake_backend):
    await controller.set_style("MSI_VGA", 0, "Wave", params={"direction": 1})
    await controller._drain_pending()
    info = next(i for i in await controller.read_live_state() if i.type == "MSI_VGA")
    assert "Wave" in info.params_by_mode                 # discovery
    assert info.current_params["direction"] == 1         # decoded read-back

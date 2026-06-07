from msi_bridge.errors import MLAPI_TIMEOUT, MLAPIStatusError


async def test_drain_does_not_hang_when_busy(controller, fake_backend):
    fake_backend.set_idle(False)               # MSI busy the whole time
    controller._sync_timeout_s = 0.05
    controller._poll_interval_s = 0.01
    await controller.set_color("MSI_MB", 0, 1, 2, 3)
    await controller._drain_pending()          # must return (timeout), not hang
    assert controller.last_apply is not None


async def test_apply_error_recorded_in_last_apply(controller, fake_backend):
    fake_backend.force_apply_error(MLAPIStatusError(MLAPI_TIMEOUT, function="apply",
                                                    message="boom"))
    await controller.set_color("MSI_MB", 0, 1, 2, 3)
    await controller._drain_pending()
    assert controller.last_apply["ok"] is False
    assert "boom" in controller.last_apply["error"]


async def test_pending_count_reflects_enqueue_and_drain(controller):
    assert controller.pending == 0
    await controller.set_color("MSI_MB", 0, 1, 2, 3)
    await controller.set_color("MSI_VGA", 0, 4, 5, 6)
    assert controller.pending == 2
    await controller._drain_pending()
    assert controller.pending == 0


async def test_apply_bulk_endpoint_path_enqueues_all(controller, fake_backend):
    failures = await controller.apply_bulk([
        {"type": "MSI_MB", "index": 0, "mode": "Static", "r": 1, "g": 2, "b": 3},
        {"type": "MSI_VGA", "index": 0, "r": 4, "g": 5, "b": 6},
    ])
    assert failures == []
    assert controller.pending == 2
    fake_backend.calls.clear()
    await controller._drain_pending()
    bulk = [c for c in fake_backend.calls if c[0] == "apply_bulk"]
    assert len(bulk) == 1 and set(bulk[0][1]) == {("MSI_MB", 0), ("MSI_VGA", 0)}


async def test_apply_bulk_invalid_item_enqueues_nothing(controller):
    failures = await controller.apply_bulk([
        {"type": "MSI_MB", "index": 0, "r": 1, "g": 2, "b": 3},
        {"type": "MSI_FAN", "index": 0, "r": 4, "g": 5, "b": 6},
    ])
    assert any(f["code"] == "AREA_NOT_FOUND" for f in failures)
    assert controller.pending == 0

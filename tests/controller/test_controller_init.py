import pytest

from msi_bridge.sdk.controller import MysticLightController


async def test_initialize_builds_inventory(fake_dll):
    ctrl = MysticLightController(dll_path=None, dll_override=fake_dll)
    await ctrl.initialize()
    try:
        areas = ctrl.areas
        assert len(areas) == 2
        mb0 = areas[0]
        assert mb0.type == "MSI_MB" and mb0.index == 0
        assert mb0.display_name == "JRGB1"
        assert mb0.device_name == "MSI MEG X670E"
        assert mb0.led_names == ["JRGB1", "JRAINBOW1_1", "JRAINBOW1_2"]
        assert mb0.max_bright == 10 and mb0.max_speed == 5
        assert mb0.static_style == "No animation"
        assert mb0.per_led_style == "Direct All Sync"

        mb1 = areas[1]
        assert mb1.type == "MSI_MB" and mb1.index == 1
        assert mb1.led_names == ["JCORSAIR1"]
        assert mb1.max_bright == 0 and mb1.max_speed == 0
        assert mb1.static_style == "Static"
        assert mb1.per_led_style == "Direct Lighting Control"
    finally:
        await ctrl.release()


async def test_initialize_calls_initialize_then_enumerate_in_order(fake_dll):
    ctrl = MysticLightController(dll_path=None, dll_override=fake_dll)
    await ctrl.initialize()
    try:
        names = [c[0] for c in fake_dll.calls]
        assert names[0] == "MLAPI_Initialize"
        assert "MLAPI_GetDeviceInfo" in names
        assert "MLAPI_GetLedName" in names
        assert "MLAPI_GetLedInfo" in names
    finally:
        await ctrl.release()


async def test_initialize_groups_led_names_by_area(fake_dll):
    ctrl = MysticLightController(dll_path=None, dll_override=fake_dll)
    await ctrl.initialize()
    try:
        # MSI_MB has 2 areas; area 0 has 3 LEDs, area 1 has 1.
        assert ctrl.areas[0].led_names == ["JRGB1", "JRAINBOW1_1", "JRAINBOW1_2"]
        assert ctrl.areas[1].led_names == ["JCORSAIR1"]
    finally:
        await ctrl.release()

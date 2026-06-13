import pytest
from pydantic import ValidationError

from msi_bridge.models import ErrorResponse, HealthResponse
from msi_bridge.mystic_light.models import (
    ApplyAreaItem,
    AreaRef,
    DevicesResponse,
    LedAreaInfo,
    LedAreaState,
    RGB,
    SetBrightnessRequest,
    SetColorRequest,
    SetSpeedRequest,
    SetStyleRequest,
)


def test_rgb_range():
    RGB(r=0, g=128, b=255)
    with pytest.raises(ValidationError):
        RGB(r=-1, g=0, b=0)
    with pytest.raises(ValidationError):
        RGB(r=256, g=0, b=0)


def test_area_ref_requires_nonempty_type():
    with pytest.raises(ValidationError):
        AreaRef(type="", index=0)
    with pytest.raises(ValidationError):
        AreaRef(type="MSI_MB", index=-1)


def test_set_color_request_merges_rgb_and_area():
    req = SetColorRequest(type="MSI_MB", index=0, r=10, g=20, b=30)
    assert req.type == "MSI_MB" and req.r == 10


def test_set_brightness_speed_min_zero():
    SetBrightnessRequest(type="X", index=0, level=0)
    SetSpeedRequest(type="X", index=0, speed=0)
    with pytest.raises(ValidationError):
        SetBrightnessRequest(type="X", index=0, level=-1)


def test_set_style_requires_nonempty():
    with pytest.raises(ValidationError):
        SetStyleRequest(type="X", index=0, style="")


def test_led_area_info_optional_static_styles():
    info = LedAreaInfo(
        type="X", index=0, display_name="A", device_name="A",
        supported_styles=["No animation"], led_names=["X1"],
        max_bright=10, max_speed=5,
        static_style="No animation", per_led_style=None,
    )
    assert info.per_led_style is None


def test_led_area_state_optional_brightness_speed():
    s = LedAreaState(
        type="X", index=0,
        color=RGB(r=0, g=0, b=0), style="No animation",
        brightness=None, speed=None,
    )
    assert s.brightness is None


def test_health_response_serialises():
    h = HealthResponse(status="ok", sdk_initialized=True, areas=3, error=None)
    assert h.model_dump()["status"] == "ok"


def test_devices_response():
    DevicesResponse(initialized=True, init_error=None, areas=[])


def test_error_response():
    ErrorResponse(
        code="MLAPI_DEVICE_NOT_FOUND",
        mlapi_code=-102,
        message="not found",
        function="MLAPI_SetLedColor",
    )


def test_apply_request_requires_at_least_one_area():
    from msi_bridge.mystic_light.models import ApplyRequest
    with pytest.raises(ValidationError):
        ApplyRequest(areas=[])


def test_apply_area_item_optional_fields_default_none():
    from msi_bridge.mystic_light.models import ApplyAreaItem
    item = ApplyAreaItem(type="MSI_MB", index=0, r=1, g=2, b=3)
    assert item.mode is None and item.brightness is None and item.speed is None


def test_apply_area_item_rejects_out_of_range_channel():
    from msi_bridge.mystic_light.models import ApplyAreaItem
    with pytest.raises(ValidationError):
        ApplyAreaItem(type="MSI_MB", index=0, r=256)


def test_led_area_info_live_fields_optional():
    from msi_bridge.mystic_light.models import LedAreaInfo
    info = LedAreaInfo(type="MSI_MB", index=0, display_name="PCH",
                       device_name="MSI MS-7D93", supported_styles=["Static"],
                       supported_modes=["Static"], led_names=[], max_bright=5,
                       max_speed=3, static_style="Static", per_led_style=None)
    assert info.mode_index is None and info.color is None


def test_health_response_pacing_fields_default():
    from msi_bridge.models import HealthResponse
    h = HealthResponse(status="ok", sdk_initialized=True, areas=7)
    assert h.pending == 0
    assert h.last_apply is None
    h2 = HealthResponse(status="ok", sdk_initialized=True, areas=7,
                        pending=2, last_apply={"ok": True, "error": None,
                                               "at": 1.0, "areas": 2})
    assert h2.pending == 2 and h2.last_apply["ok"] is True


def test_apply_item_and_style_accept_params():
    item = ApplyAreaItem(type="MSI_VGA", index=0, mode="Wave",
                         params={"direction": 1})
    assert item.params == {"direction": 1}
    st = SetStyleRequest(type="MSI_VGA", index=0, style="Wave",
                         params={"direction": 1})
    assert st.params == {"direction": 1}
    assert ApplyAreaItem(type="MSI_MB", index=0).params is None


def test_area_info_has_param_discovery_fields():
    info = LedAreaInfo(
        type="MSI_VGA", index=0, display_name="GPU", device_name="GPU",
        supported_styles=[], supported_modes=[], led_names=[],
        max_bright=5, max_speed=3, static_style=None, per_led_style=None,
    )
    assert info.params_by_mode == {}
    assert info.current_params is None


def test_allsync_models():
    from msi_bridge.mystic_light.models import AllSyncState, SetAllSyncRequest
    st = AllSyncState(devices=["MSI_MB", "MSI_DRAM"], mode="Breath",
                      params={"color": [255, 0, 255]})
    assert st.devices == ["MSI_MB", "MSI_DRAM"]
    req = SetAllSyncRequest(devices=["MSI_MB"], mode="Steady",
                            params={"color": [1, 2, 3]})
    assert req.mode == "Steady" and req.params == {"color": [1, 2, 3]}
    # params optional (Off/Wave/ColorCycle take none)
    assert SetAllSyncRequest(devices=["MSI_MB"], mode="Off").params is None
    # at least one device required
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        SetAllSyncRequest(devices=[], mode="Off")

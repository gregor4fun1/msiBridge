import ctypes
from ctypes import c_uint32, c_void_p, pointer

from comtypes import BSTR

from msi_bridge.sdk.safearray import bstr_safearray_to_list
from tests.fakes.mlapi_dll import (
    AreaSpec,
    FakeMlapiDll,
)


def _device_info():
    return [
        AreaSpec(type="MSI_MB", led_count=2,
                 areas=[
                     {"name": "JRGB1", "styles": ["No animation", "Breathing", "Direct All Sync"],
                      "leds": ["JRGB1", "JRAINBOW1_1"], "max_bright": 10, "max_speed": 5},
                     {"name": "JCORSAIR1", "styles": ["Static", "Direct Lighting Control"],
                      "leds": ["JCORSAIR1_1"], "max_bright": 0, "max_speed": 0},
                 ],
                 device_name="MSI Mainboard"),
    ]


def test_initialize_returns_ok():
    dll = FakeMlapiDll(_device_info())
    assert dll.MLAPI_Initialize() == 0


def test_get_device_info_returns_types_and_counts():
    dll = FakeMlapiDll(_device_info())
    dll.MLAPI_Initialize()
    types_p = c_void_p()
    counts_p = c_void_p()
    rc = dll.MLAPI_GetDeviceInfo(pointer(types_p), pointer(counts_p))
    assert rc == 0
    assert bstr_safearray_to_list(types_p) == ["MSI_MB"]
    assert bstr_safearray_to_list(counts_p) == ["2"]


def test_set_led_color_records_call():
    dll = FakeMlapiDll(_device_info())
    dll.MLAPI_Initialize()
    # Must set style first or color is silently ignored
    dll.MLAPI_SetLedStyle(BSTR("MSI_MB"), 0, BSTR("No animation"))
    rc = dll.MLAPI_SetLedColor(BSTR("MSI_MB"), 0, 200, 100, 50)
    assert rc == 0
    assert ("MLAPI_SetLedColor", "MSI_MB", 0, 200, 100, 50) in dll.calls
    assert dll.current_color[("MSI_MB", 0)] == (200, 100, 50)


def test_set_led_color_under_animated_style_is_silently_ignored():
    dll = FakeMlapiDll(_device_info())
    dll.MLAPI_Initialize()
    dll.MLAPI_SetLedStyle(BSTR("MSI_MB"), 0, BSTR("Breathing"))
    rc = dll.MLAPI_SetLedColor(BSTR("MSI_MB"), 0, 200, 100, 50)
    assert rc == 0  # SDK returns OK but does nothing
    assert ("MSI_MB", 0) not in dll.current_color


def test_unknown_device_returns_not_found():
    dll = FakeMlapiDll(_device_info())
    dll.MLAPI_Initialize()
    rc = dll.MLAPI_SetLedColor(BSTR("MSI_VGA"), 0, 0, 0, 0)
    assert rc == -102  # MLAPI_DEVICE_NOT_FOUND

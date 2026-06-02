import ctypes
from unittest.mock import MagicMock

from msi_bridge.sdk.bindings import MLAPI_FUNCTIONS, apply_bindings


def test_all_functions_listed():
    # 23 unique MLAPI_* exports per sdk/MysticLight_SDK_Reference.md
    assert len(MLAPI_FUNCTIONS) == 23


def test_apply_sets_restype_and_argtypes_on_mock_dll():
    fake_dll = MagicMock()
    # Each attribute access creates a MagicMock that records assignments.
    apply_bindings(fake_dll)
    # Spot-check a few of the more interesting signatures:
    init = fake_dll.MLAPI_Initialize
    assert init.restype is ctypes.c_int
    assert init.argtypes == []

    sc = fake_dll.MLAPI_SetLedColor
    assert sc.restype is ctypes.c_int
    assert len(sc.argtypes) == 5  # BSTR, idx, R, G, B

    si = fake_dll.MLAPI_GetDeviceInfo
    assert si.restype is ctypes.c_int
    assert len(si.argtypes) == 2  # SAFEARRAY**, SAFEARRAY**


def test_all_function_names_match_dll_exports():
    expected = {
        "MLAPI_Initialize", "MLAPI_Release", "MLAPI_GetErrorMessage",
        "MLAPI_GetDeviceInfo", "MLAPI_GetDeviceName", "MLAPI_GetDeviceNameEx",
        "MLAPI_GetLedInfo", "MLAPI_GetLedName",
        "MLAPI_GetLedColor", "MLAPI_GetLedStyle",
        "MLAPI_GetLedMaxBright", "MLAPI_GetLedBright",
        "MLAPI_GetLedMaxSpeed", "MLAPI_GetLedSpeed",
        "MLAPI_SetLedColor", "MLAPI_SetLedColors", "MLAPI_SetLedColorsSync",
        "MLAPI_SetLedColorEx", "MLAPI_SetLedColorSync",
        "MLAPI_SetLedStyle", "MLAPI_SetLedBright", "MLAPI_SetLedSpeed",
        "MLAPI_MysticLightControlNotify",
    }
    names = {name for name, _, _ in MLAPI_FUNCTIONS}
    # All exposed names must be in the canonical set:
    assert names.issubset(expected)

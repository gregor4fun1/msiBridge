import pytest

from msi_bridge.mystic_light.errors import (
    MLAPI_STATUS_NAMES,
    MLAPIStatusError,
    SdkNotInitializedError,
    mlapi_status_to_http,
    raise_for_status,
)


def test_status_names_complete():
    assert MLAPI_STATUS_NAMES[0] == "MLAPI_OK"
    assert MLAPI_STATUS_NAMES[-1] == "MLAPI_ERROR"
    assert MLAPI_STATUS_NAMES[-2] == "MLAPI_TIMEOUT"
    assert MLAPI_STATUS_NAMES[-3] == "MLAPI_NO_IMPLEMENTED"
    assert MLAPI_STATUS_NAMES[-4] == "MLAPI_NOT_INITIALIZED"
    assert MLAPI_STATUS_NAMES[-101] == "MLAPI_INVALID_ARGUMENT"
    assert MLAPI_STATUS_NAMES[-102] == "MLAPI_DEVICE_NOT_FOUND"
    assert MLAPI_STATUS_NAMES[-103] == "MLAPI_NOT_SUPPORTED"


def test_http_mapping():
    assert mlapi_status_to_http(-102) == 404
    assert mlapi_status_to_http(-101) == 422   # invalid argument = unprocessable
    assert mlapi_status_to_http(-103) == 409
    assert mlapi_status_to_http(-4) == 503
    assert mlapi_status_to_http(-3) == 503
    assert mlapi_status_to_http(-2) == 502
    assert mlapi_status_to_http(-1) == 502
    assert mlapi_status_to_http(-999) == 500  # unknown -> 500


def test_raise_for_status_ok_returns_none():
    raise_for_status(0, function="MLAPI_Initialize", message="ok")


def test_raise_for_status_nonzero_raises():
    with pytest.raises(MLAPIStatusError) as ei:
        raise_for_status(-102, function="MLAPI_SetLedColor", message="not found")
    assert ei.value.code == -102
    assert ei.value.name == "MLAPI_DEVICE_NOT_FOUND"
    assert ei.value.function == "MLAPI_SetLedColor"
    assert "not found" in ei.value.message


def test_sdk_not_initialized_is_distinct_class():
    e = SdkNotInitializedError("DLL missing")
    assert "DLL missing" in str(e)

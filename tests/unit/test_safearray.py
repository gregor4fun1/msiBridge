import pytest

from msi_bridge.sdk.safearray import (
    bstr_safearray_to_list,
    list_to_bstr_safearray,
)


def test_round_trip_basic():
    items = ["MSI_MB", "MSI_VGA", "MSI_DT"]
    sa = list_to_bstr_safearray(items)
    out = bstr_safearray_to_list(sa)
    assert out == items


def test_round_trip_empty():
    sa = list_to_bstr_safearray([])
    assert bstr_safearray_to_list(sa) == []


def test_round_trip_unicode():
    items = ["JRGB1", "区域1", "LED:A:B"]
    sa = list_to_bstr_safearray(items)
    assert bstr_safearray_to_list(sa) == items


def test_round_trip_colon_separated():
    """GetLedName returns 'areaIndex:ledName' format."""
    items = ["0:JRGB1", "0:JRAINBOW1_1", "1:JCORSAIR1"]
    sa = list_to_bstr_safearray(items)
    assert bstr_safearray_to_list(sa) == items

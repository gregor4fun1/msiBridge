"""Helpers to marshal SAFEARRAY<BSTR> between Python and the MLAPI DLL.

The MSI SDK exposes BSTR arrays as ``SAFEARRAY**`` out-parameters and inputs.
We use comtypes to allocate, populate, and read SAFEARRAYs and ensure they
are freed even on error paths.
"""
from __future__ import annotations

import ctypes
from ctypes import POINTER, byref, c_long, c_void_p, cast

from comtypes import BSTR
from comtypes.automation import VT_BSTR
from comtypes.safearray import _safearray_type_cache  # noqa: F401  (ensures loaded)
from comtypes.safearray import _midlSAFEARRAY
from comtypes._safearray import (
    SafeArrayDestroy,
    SafeArrayGetLBound,
    SafeArrayGetUBound,
    SafeArrayGetElement,
    tagSAFEARRAY,
)

# The comtypes-typed LP_SAFEARRAY_BSTR type — used to create and unpack arrays.
_SA_BSTR = _midlSAFEARRAY(BSTR)

# Pointer to SAFEARRAY structure (typed) for bound/element queries.
_LP_SAFEARRAY = POINTER(tagSAFEARRAY)

# SafeArrayDestroy, SafeArrayGetLBound, SafeArrayGetUBound, SafeArrayGetElement
# are imported from comtypes._safearray; they use WinDLL("oleaut32") internally
# and accept POINTER(tagSAFEARRAY) (not c_void_p), so we cast before calling.
#
# NOTE: The plan proposed using OleDLL("OleAut32.dll") directly with c_void_p
# pointers, but OleDLL wraps every call to check the return value as HRESULT.
# SafeArrayCreateVector returns a pointer (not HRESULT), so OleDLL raises
# OverflowError on Python 3.14 when the pointer value exceeds 0x7FFFFFFF.
# We avoid this by delegating to comtypes' own _safearray bindings (WinDLL)
# and the _midlSAFEARRAY(BSTR) higher-level API.


def list_to_bstr_safearray(items: list[str]) -> c_void_p:
    """Allocate a SAFEARRAY of VT_BSTR and populate it from the given strings.

    Returns an opaque pointer (``c_void_p``). The caller owns it and must
    pass it to :func:`destroy_safearray` (or hand it to the DLL, which will
    free it on success — but on failure paths, the caller is responsible).
    """
    pa = _SA_BSTR.create(items)
    if not pa:
        raise MemoryError("SafeArrayCreateVector failed")
    # Cast the typed LP_SAFEARRAY_BSTR to a plain c_void_p for opaque storage.
    return cast(pa, c_void_p)


def bstr_safearray_to_list(psa: c_void_p) -> list[str]:
    """Read a SAFEARRAY of VT_BSTR into a list of Python strings.

    Does not destroy the SAFEARRAY — callers that own the array should call
    :func:`destroy_safearray` afterwards.
    """
    if not psa:
        return []
    # Cast opaque pointer back to typed LP_SAFEARRAY_BSTR so comtypes can
    # navigate the SAFEARRAY structure.
    pa = cast(psa, _SA_BSTR)
    return list(pa.unpack())


def destroy_safearray(psa: c_void_p) -> None:
    """Free a SAFEARRAY allocated by :func:`list_to_bstr_safearray`."""
    if psa:
        pa = cast(psa, _LP_SAFEARRAY)
        SafeArrayDestroy(pa)

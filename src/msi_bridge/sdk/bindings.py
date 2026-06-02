"""ctypes signature declarations for the 23 MLAPI functions we use.

We expose ``MLAPI_FUNCTIONS``: a list of (name, restype, argtypes) tuples.
``apply_bindings(dll)`` walks the list and sets restype/argtypes on each
attribute of the given CDLL-like object, so the function can be called
through standard ctypes calling convention (cdecl).

Reference: ``sdk/MysticLight_SDK_Reference.md`` — always cite this, never
the raw PDF or the buggy C# wrapper.

Key choices (see "Discrepancies & Gotchas" in the reference):
- MLAPI_GetLedStyle uses BSTR* (single string), not SAFEARRAY.
- MLAPI_SetLedColorsSync uses the 5-arg per-LED form from the C# WPF demo.
"""
from __future__ import annotations

import ctypes
from ctypes import POINTER, c_int, c_uint32, c_void_p

from comtypes import BSTR

# Type aliases for clarity in the function table.
_DWORD = c_uint32
_BSTR = BSTR
_BSTR_OUT = POINTER(BSTR)
_SAFEARRAY_OUT = POINTER(c_void_p)  # SAFEARRAY** (out)
_SAFEARRAY_IN = POINTER(c_void_p)   # SAFEARRAY** (in by-ref, same C type)
_DWORD_ARRAY = POINTER(_DWORD)       # DWORD* (input array)
_DWORD_OUT = POINTER(_DWORD)

# CallbackDelegate = void(*)()
CALLBACK_TYPE = ctypes.CFUNCTYPE(None)


# (name, restype, argtypes)
MLAPI_FUNCTIONS: list[tuple[str, type, list[type]]] = [
    # Lifecycle
    ("MLAPI_Initialize",            c_int, []),
    ("MLAPI_Release",               c_int, []),
    ("MLAPI_GetErrorMessage",       c_int, [c_int, _BSTR_OUT]),

    # Device enumeration
    ("MLAPI_GetDeviceInfo",         c_int, [_SAFEARRAY_OUT, _SAFEARRAY_OUT]),
    ("MLAPI_GetDeviceName",         c_int, [_BSTR, _SAFEARRAY_OUT]),
    ("MLAPI_GetDeviceNameEx",       c_int, [_BSTR, _DWORD, _BSTR_OUT]),

    # LED info & state
    ("MLAPI_GetLedInfo",            c_int, [_BSTR, _DWORD, _BSTR_OUT, _SAFEARRAY_OUT]),
    ("MLAPI_GetLedName",            c_int, [_BSTR, _SAFEARRAY_OUT]),
    ("MLAPI_GetLedColor",           c_int, [_BSTR, _DWORD, _DWORD_OUT, _DWORD_OUT, _DWORD_OUT]),
    ("MLAPI_GetLedStyle",           c_int, [_BSTR, _DWORD, _BSTR_OUT]),
    ("MLAPI_GetLedMaxBright",       c_int, [_BSTR, _DWORD, _DWORD_OUT]),
    ("MLAPI_GetLedBright",          c_int, [_BSTR, _DWORD, _DWORD_OUT]),
    ("MLAPI_GetLedMaxSpeed",        c_int, [_BSTR, _DWORD, _DWORD_OUT]),
    ("MLAPI_GetLedSpeed",           c_int, [_BSTR, _DWORD, _DWORD_OUT]),

    # Setters (per-area / per-LED variants)
    ("MLAPI_SetLedColor",           c_int, [_BSTR, _DWORD, _DWORD, _DWORD, _DWORD]),
    ("MLAPI_SetLedColors",          c_int, [_BSTR, _DWORD, _SAFEARRAY_IN, _DWORD_ARRAY, _DWORD_ARRAY, _DWORD_ARRAY]),
    ("MLAPI_SetLedColorsSync",      c_int, [_BSTR, _SAFEARRAY_IN, _DWORD_ARRAY, _DWORD_ARRAY, _DWORD_ARRAY]),
    ("MLAPI_SetLedColorEx",         c_int, [_BSTR, _DWORD, _BSTR, _DWORD, _DWORD, _DWORD, _DWORD]),
    ("MLAPI_SetLedColorSync",       c_int, [_BSTR, _DWORD, _BSTR, _DWORD, _DWORD, _DWORD, _DWORD]),
    ("MLAPI_SetLedStyle",           c_int, [_BSTR, _DWORD, _BSTR]),
    ("MLAPI_SetLedBright",          c_int, [_BSTR, _DWORD, _DWORD]),
    ("MLAPI_SetLedSpeed",           c_int, [_BSTR, _DWORD, _DWORD]),

    # Callback
    ("MLAPI_MysticLightControlNotify", c_int, [CALLBACK_TYPE]),
]


def apply_bindings(dll: ctypes.CDLL) -> None:
    """Set restype/argtypes on every MLAPI_* attribute of the given CDLL."""
    for name, restype, argtypes in MLAPI_FUNCTIONS:
        fn = getattr(dll, name)
        fn.restype = restype
        fn.argtypes = argtypes

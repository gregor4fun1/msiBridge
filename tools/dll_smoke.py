"""Minimal direct DLL call — no bridge, no asyncio, no executor.

Initialises the SDK, picks the first area, queries its current style,
calls SetLedStyle (to whatever the current style is — should be a no-op),
then SetLedColor. Each call is wrapped in a watchdog thread that prints
if the call doesn't return within 8 seconds.

If THIS hangs the same way as the bridge, the problem is the SDK/firmware
itself and our bridge code has nothing to do with it.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import c_uint32, c_void_p, pointer

from comtypes import BSTR

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent.parent / "src"))

from msi_bridge.sdk.bindings import apply_bindings
from msi_bridge.sdk.safearray import bstr_safearray_to_list, destroy_safearray

DLL_PATH = r"C:\Users\gzadr\PycharmProjects\msiBridge\sdk\MysticLight_SDK_x64.dll"


def watchdog(label: str, seconds: float = 8.0):
    fired = threading.Event()

    def _bark():
        if not fired.wait(seconds):
            print(f"!! [{label}] STILL RUNNING after {seconds}s — DLL is hung", flush=True)

    t = threading.Thread(target=_bark, daemon=True)
    t.start()
    return fired


def call(dll, fn_name: str, *args, timeout: float = 8.0) -> int:
    fn = getattr(dll, fn_name)
    print(f"-> {fn_name}", flush=True)
    fired = watchdog(fn_name, timeout)
    t0 = time.monotonic()
    rc = fn(*args)
    dt = (time.monotonic() - t0) * 1000
    fired.set()
    print(f"<- {fn_name} rc={rc} ({dt:.1f} ms)", flush=True)
    return rc


def main() -> None:
    print(f"loading {DLL_PATH}", flush=True)
    dll = ctypes.CDLL(DLL_PATH)
    apply_bindings(dll)

    rc = call(dll, "MLAPI_Initialize")
    if rc != 0:
        print(f"Init failed: {rc}")
        return

    p_types = c_void_p()
    p_counts = c_void_p()
    call(dll, "MLAPI_GetDeviceInfo", pointer(p_types), pointer(p_counts))
    types = bstr_safearray_to_list(p_types)
    counts = [int(c) for c in bstr_safearray_to_list(p_counts)]
    destroy_safearray(p_types)
    destroy_safearray(p_counts)
    print(f"   devices: {list(zip(types, counts))}", flush=True)

    type0 = types[0]
    print(f"\n--- area {type0}[0] ---", flush=True)

    cur_style = BSTR()
    call(dll, "MLAPI_GetLedStyle", BSTR(type0), c_uint32(0), pointer(cur_style))
    print(f"   current style: {cur_style.value!r}", flush=True)

    r = c_uint32(); g = c_uint32(); b = c_uint32()
    call(dll, "MLAPI_GetLedColor",
         BSTR(type0), c_uint32(0), pointer(r), pointer(g), pointer(b))
    print(f"   current rgb: ({r.value},{g.value},{b.value})", flush=True)

    # Now try a write. Use the same style it already is (no actual change)
    # to isolate write-lock vs style-switch.
    print("\n--- WRITE TEST ---", flush=True)
    call(dll, "MLAPI_SetLedStyle",
         BSTR(type0), c_uint32(0), BSTR(cur_style.value))
    call(dll, "MLAPI_SetLedColor",
         BSTR(type0), c_uint32(0), c_uint32(255), c_uint32(0), c_uint32(0))

    call(dll, "MLAPI_Release")
    print("\nDONE — DLL is responsive.", flush=True)


if __name__ == "__main__":
    main()

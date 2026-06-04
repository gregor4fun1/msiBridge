"""Use the OLD SDK (MysticLight_SDK_x64.dll) to enumerate areas with the
proper user-facing labels (PCH, Audio Line, JARGB_V2_1, ...).

Reads still work on the old SDK even though writes deadlock — we exploit
that to get the friendly names without having to empirically probe each
candidate byte in the new .NET enum.

Runs in the 64-bit venv (the old DLL is x64 native).

Outputs for each area:
- display_name (MSI Center's label)
- per-LED names (might give us hints to match new-SDK enum bytes)
- supported styles
- current color
- current style
"""
from __future__ import annotations

import ctypes
import sys
from collections import defaultdict
from ctypes import c_uint32, c_void_p, pointer
from pathlib import Path

# Use the local bridge package's bindings + safearray helpers from the
# 64-bit venv (the original code path)
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from comtypes import BSTR
from msi_bridge.sdk.bindings import apply_bindings
from msi_bridge.sdk.safearray import bstr_safearray_to_list, destroy_safearray

DLL_PATH = r"C:\Users\gzadr\PycharmProjects\msiBridge\sdk\MysticLight_SDK_x64.dll"


def main() -> None:
    print(f"Loading {DLL_PATH}")
    dll = ctypes.CDLL(DLL_PATH)
    apply_bindings(dll)

    if dll.MLAPI_Initialize() != 0:
        print("MLAPI_Initialize failed")
        return

    # GetDeviceInfo → types + per-type area counts
    p_types = c_void_p()
    p_counts = c_void_p()
    rc = dll.MLAPI_GetDeviceInfo(pointer(p_types), pointer(p_counts))
    if rc != 0:
        print(f"GetDeviceInfo failed: {rc}")
        return
    types = bstr_safearray_to_list(p_types)
    counts = [int(c) for c in bstr_safearray_to_list(p_counts)]
    destroy_safearray(p_types)
    destroy_safearray(p_counts)

    print(f"\n=== Devices: {list(zip(types, counts))} ===\n")

    for type_, count in zip(types, counts):
        print(f"\n--- Device type: {type_}  ({count} areas) ---")

        # GetLedName → list of "area_idx:led_name" strings across all areas
        p_ledname = c_void_p()
        rc = dll.MLAPI_GetLedName(BSTR(type_), pointer(p_ledname))
        if rc == 0:
            names_raw = bstr_safearray_to_list(p_ledname)
            destroy_safearray(p_ledname)
            grouped: dict[int, list[str]] = defaultdict(list)
            for s in names_raw:
                aidx, _, led_name = s.partition(":")
                try:
                    grouped[int(aidx)].append(led_name)
                except ValueError:
                    grouped[-1].append(s)
            print(f"  per-LED names grouped by area:")
            for ai in sorted(grouped):
                print(f"    area {ai}: {grouped[ai]}")
        else:
            print(f"  GetLedName failed: rc={rc}")

        # For each area: GetLedInfo (display_name + supported_styles),
        # GetLedColor (R,G,B), GetLedStyle (current style name)
        for idx in range(count):
            p_name = BSTR()
            p_styles = c_void_p()
            rc = dll.MLAPI_GetLedInfo(BSTR(type_), c_uint32(idx),
                                       pointer(p_name), pointer(p_styles))
            if rc != 0:
                print(f"  area {idx}: GetLedInfo failed rc={rc}")
                continue
            display = p_name.value or f"<no-name {idx}>"
            styles = bstr_safearray_to_list(p_styles)
            destroy_safearray(p_styles)

            r = c_uint32(); g = c_uint32(); b = c_uint32()
            rc = dll.MLAPI_GetLedColor(BSTR(type_), c_uint32(idx),
                                        pointer(r), pointer(g), pointer(b))
            color_str = f"({r.value},{g.value},{b.value})" if rc == 0 else "<err>"

            style_bs = BSTR()
            rc = dll.MLAPI_GetLedStyle(BSTR(type_), c_uint32(idx), pointer(style_bs))
            style_str = style_bs.value if rc == 0 and style_bs.value else "<err>"

            print(f"\n  [{idx}] '{display}'")
            print(f"      current_color = {color_str}")
            print(f"      current_style = {style_str!r}")
            print(f"      supported_styles = {styles}")

    dll.MLAPI_Release()


if __name__ == "__main__":
    main()

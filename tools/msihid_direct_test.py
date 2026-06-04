r"""Diagnose — call MSI's OWN MsiHid.dll directly via ctypes (no .NET wrapper).

If LEDs go green with this path:
  -> 185-byte buffer is correct; MysticLight_AllDevice.dll wrapper has a bug
     and direct hidapi has some difference vs MsiHid.dll's SetFeature.
If LEDs still rainbow:
  -> 185-byte buffer is wrong, or MSI Center sends additional commands we
     don't replicate.

MUST run on the 32-bit .venv32 because MsiHid.dll is i386.

Run with MSI services stopped:
    Stop-Service MSI_Center_Service,Mystic_Light_Service -Force
    & ".venv32\Scripts\python.exe" tools\msihid_direct_test.py
"""
from __future__ import annotations

import ctypes
import struct
import sys
import time
from ctypes import c_int, c_uint8, c_uint16, c_uint64, c_void_p
from pathlib import Path

assert struct.calcsize("P") == 4, "Must run on 32-bit Python (.venv32)"

DLL_PATH = Path(r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\Lib\MsiHid.dll")

if not DLL_PATH.is_file():
    sys.exit(f"MsiHid.dll not found at {DLL_PATH}")

# Add the Lib dir to DLL search path so MsiHid.dll can load its own deps
import os
os.add_dll_directory(str(DLL_PATH.parent))

# Load with WinDLL (cdecl) -- per [DllImport(CallingConvention.Cdecl)]
dll = ctypes.cdll.LoadLibrary(str(DLL_PATH))

dll.openMyDevice_Read.argtypes = [c_uint16, c_uint16, c_uint16, c_uint16, c_uint16]
dll.openMyDevice_Read.restype = c_void_p

dll.CloseDevice.argtypes = [c_void_p]
dll.CloseDevice.restype = c_int

# byte[] is marshalled to c_uint8 pointer; ulong in C# = uint64
dll.SetFeature.argtypes = [c_void_p, ctypes.POINTER(c_uint8), c_uint64]
dll.SetFeature.restype = c_int

dll.GetFeature.argtypes = [c_void_p, ctypes.POINTER(c_uint8), c_uint64]
dll.GetFeature.restype = c_int

# 185-byte default + JARGB_V2_2 green patches (same buffer as the PoC).
FEATURE_DATA_DEFAULT = bytes([
    0x52, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    0x00, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    0x03, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    0x03, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    0x00, 0x14, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00,
    0x80, 0x00, 0x14, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF,
    0x00, 0x82, 0x4C, 0x0A, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00,
    0xFF, 0x00, 0x80, 0x00, 0x1A, 0xFF, 0x00, 0x00, 0xA8, 0x00,
    0xFF, 0x00, 0xBF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00,
])
assert len(FEATURE_DATA_DEFAULT) == 185

buf = bytearray(FEATURE_DATA_DEFAULT)
# JARGB_V2_2 (area=42) -> NoAnimation + green
buf[42] = 1                                 # mode = NoAnimation (no-op, already 1)
buf[43:46] = bytes([0, 255, 0])             # C1_R/G/B = green
buf[46] = (buf[46] & 0x80) | (10 << 2) | 1  # brightness=10, speed=1
buf[47:50] = bytes([0, 255, 0])             # C2 also green (no-op other than R)
buf[50] |= 0x80                             # ColorSel = UserDefined (no-op)
buf[184] = 0                                # Save = false
assert buf[0] == 0x52 and len(buf) == 185

# Try opening for VID=0x1462 PID=0x7D93 with various MI/COL combinations
candidates = [(0, 0), (0, 1), (1, 0), (0xFFFF, 0xFFFF)]
handle = None
opened = None
for mi, col in candidates:
    print(f"openMyDevice_Read(0x1462, 0x7D93, MI=0x{mi:04X}, COL=0x{col:04X}, devNum=1) -> ", end="")
    h = dll.openMyDevice_Read(0x1462, 0x7D93, mi, col, 1)
    print(f"handle=0x{h or 0:X}")
    if h:
        handle = h
        opened = (mi, col)
        break

if not handle:
    sys.exit("openMyDevice_Read returned NULL for all candidates. Is MSI service holding the handle?")

# Send the buffer
print(f"\nSetFeature on handle 0x{handle:X} with 185-byte JARGB_V2_2 green buffer...")
arr = (c_uint8 * 185).from_buffer_copy(bytes(buf))
rc = dll.SetFeature(handle, arr, 185)
print(f"  -> rc = {rc} (1 = success per decomp)")

# Wait for visual feedback
print("\nGive me 3 sec to look at the board...")
time.sleep(3)

# Read back
print("\nGetFeature read-back...")
readback = (c_uint8 * 185)()
readback[0] = 0x52  # Report ID prefix is required for GET_REPORT
rc2 = dll.GetFeature(handle, readback, 185)
print(f"  -> rc = {rc2}")
rb = bytes(readback)
print(f"  Report ID    : 0x{rb[0]:02X} (expect 0x52)")
print(f"  JARGB_V2_2 mode [42] : 0x{rb[42]:02X} (expect 0x01)")
print(f"  JARGB_V2_2 RGB1 [43..45] : {rb[43:46].hex()} (expect 00ff00)")
print(f"  JARGB_V2_2 style [46]: 0x{rb[46]:02X} (expect 0x29)")
print(f"  JARGB_V2_2 ColorSel [50]: 0x{rb[50]:02X} (bit7 should be 1)")

# Diff full payload
diffs = [(i, FEATURE_DATA_DEFAULT[i], rb[i]) for i in range(185) if FEATURE_DATA_DEFAULT[i] != rb[i]]
print(f"\nReadback diff from SDK default: {len(diffs)} bytes differ")
for i, was, now in diffs[:30]:
    print(f"  [{i:3d}] default 0x{was:02X} -> readback 0x{now:02X}")
if len(diffs) > 30:
    print(f"  ... and {len(diffs)-30} more")

dll.CloseDevice(handle)
print("\nClosed. Watch the board for the next 5 seconds, then re-open MSI Center if you need normal control.")

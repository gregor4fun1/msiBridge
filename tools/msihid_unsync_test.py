r"""Test: write 185-byte buffer with all Combine/Sync bits cleared so
JARGB_V2_2 (area 42) AND OnboardLED (area 74) are independent.
JARGB_V2_2 -> static GREEN. OnboardLED -> static BLUE.

Per docs/superpowers/notes/2026-06-04-ledkeeper2-apply-sequence.md sec.
"Probable explanation for our PoC failure": FeatureData[82] default 0xBF
has OnboardSync + 5x CombineJ* flags set, so writes to area 42 are echoed
from OnboardLED (which defaults to RainbowWave). Clearing those bits
makes each area independent.

Run on 32-bit .venv32 (MsiHid.dll is i386). Must kill MSI services first.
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
import os; os.add_dll_directory(str(DLL_PATH.parent))
dll = ctypes.cdll.LoadLibrary(str(DLL_PATH))
dll.openMyDevice_Read.argtypes = [c_uint16]*5; dll.openMyDevice_Read.restype = c_void_p
dll.CloseDevice.argtypes = [c_void_p]; dll.CloseDevice.restype = c_int
dll.SetFeature.argtypes = [c_void_p, ctypes.POINTER(c_uint8), c_uint64]; dll.SetFeature.restype = c_int
dll.GetFeature.argtypes = [c_void_p, ctypes.POINTER(c_uint8), c_uint64]; dll.GetFeature.restype = c_int

# Build buffer from scratch -- ALL Combine/Sync bits forced OFF
buf = bytearray(185)
buf[0] = 0x52  # Report ID

# JRGB1 (area 1) -- leave at default static red so it's not Rainbow either
buf[1] = 0x01; buf[2] = 0xFF; buf[3] = 0x00; buf[4] = 0x00
buf[5] = 0x28; buf[6] = 0xFF; buf[7] = 0x00; buf[8] = 0x00
buf[9] = 0x80  # ColorSel bit7=UserDefined

# JPIPE1 (11) -- static red
buf[11] = 0x01; buf[12] = 0xFF; buf[13] = 0x00; buf[14] = 0x00
buf[15] = 0x28; buf[16] = 0xFF; buf[17] = 0x00; buf[18] = 0x00
buf[19] = 0x80
# JPIPE1 cycle (20) -- zero (LK2 default is 0)
buf[20] = 0x00

# JPIPE2 (21) -- static red
buf[21] = 0x01; buf[22] = 0xFF; buf[23] = 0x00; buf[24] = 0x00
buf[25] = 0x28; buf[26] = 0xFF; buf[27] = 0x00; buf[28] = 0x00
buf[29] = 0x80
buf[30] = 0x00

# JRAINBOW1 (31) -- static red
buf[31] = 0x01; buf[32] = 0xFF; buf[33] = 0x00; buf[34] = 0x00
buf[35] = 0x28; buf[36] = 0xFF; buf[37] = 0x00; buf[38] = 0x00
buf[39] = 0x80
buf[40] = 0x00
buf[41] = 0x14  # JRAINBOW1 LED count = 20

# *** JRAINBOW2 (42) = JARGB_V2_2 -- STATIC GREEN ***
buf[42] = 0x01            # mode = NoAnimation
buf[43] = 0x00; buf[44] = 0xFF; buf[45] = 0x00   # Color1 = green
buf[46] = (10 << 2) | 1   # brightness 10, speed 1 -> 0x29
buf[47] = 0x00; buf[48] = 0xFF; buf[49] = 0x00   # Color2 = green
buf[50] = 0x80            # ColorSel bit7 = UserDefined
buf[51] = 0x00
buf[52] = 0x14            # JRAINBOW2 LED count = 20

# JCORSAIR (53) -- static red, ColorSel=UserDefined, FanType=HD(1)
buf[53] = 0x01; buf[54] = 0xFF; buf[55] = 0x00; buf[56] = 0x00
buf[57] = 0x28; buf[58] = 0xFF; buf[59] = 0x00; buf[60] = 0x00
buf[61] = 0x82            # ColorSel(1)+FanType(HD)
buf[62] = 0x4C            # CorsairQuantity (default 19 packed)
buf[63] = 0x0A            # LEDNum_JCORSAIR = 10

# JCORSAIR_OuterLL120 (64) -- static red
buf[64] = 0x01; buf[65] = 0xFF; buf[66] = 0x00; buf[67] = 0x00
buf[68] = 0x28; buf[69] = 0xFF; buf[70] = 0x00; buf[71] = 0x00
buf[72] = 0x80            # ColorSel bit7=UserDefined, bit0=LL120OuterIndividual OFF
buf[73] = 0x00

# *** OnboardLED (74) -- STATIC BLUE (so we see if it's independent) ***
buf[74] = 0x01            # mode = NoAnimation
buf[75] = 0x00; buf[76] = 0x00; buf[77] = 0xFF   # Color1 = BLUE
buf[78] = (10 << 2) | 1   # 0x29 -- bit7=0 (CombineJRGB OFF)
buf[79] = 0x00; buf[80] = 0x00; buf[81] = 0xFF   # Color2 = blue
buf[82] = 0x80            # *** bits 0..5 = 0 -> all Combine OFF, bit7=UserDefined ***
buf[83] = 0x00            # CombineJPIPE3 OFF, CombineJAF1 OFF

# OnBoardLED1..10 -- mode=Disable (already 0)
# [84..183] left zero

buf[184] = 0  # Save=false (volatile)
assert len(buf) == 185 and buf[0] == 0x52

handle = dll.openMyDevice_Read(0x1462, 0x7D93, 0, 0, 1)
print(f"handle = 0x{handle or 0:X}")
if not handle: sys.exit("openMyDevice_Read returned NULL")

# Send three times in a row to defeat any possible race
for i in range(3):
    arr = (c_uint8 * 185).from_buffer_copy(bytes(buf))
    rc = dll.SetFeature(handle, arr, 185)
    print(f"SetFeature #{i+1} -> rc={rc}")
    time.sleep(0.05)

print("\nWAIT 5 sec — schau aufs Board:")
print("  PCH/OnboardLED (Mainboard-Beleuchtung)  -> BLAU statisch")
print("  JARGB_V2_2 (rechter ARGB-Strip-Header)  -> GRUEN statisch")
print("  Andere Areas                             -> ROT statisch")
for s in range(5,0,-1):
    print(f"  {s}...", end=" ", flush=True)
    time.sleep(1)
print("\n")

# Readback
readback = (c_uint8 * 185)(); readback[0] = 0x52
dll.GetFeature(handle, readback, 185)
rb = bytes(readback)
print(f"Readback [82] (OnboardLED ColorSel/Sync): 0x{rb[82]:02X} (we sent 0x80)")
print(f"Readback [78] (OnboardLED Style/Combine): 0x{rb[78]:02X} (we sent 0x29)")
print(f"Readback [42] (JARGB_V2_2 mode): 0x{rb[42]:02X} (we sent 0x01)")
print(f"Readback [50] (JARGB_V2_2 ColorSel): 0x{rb[50]:02X} (we sent 0x80)")

dll.CloseDevice(handle)

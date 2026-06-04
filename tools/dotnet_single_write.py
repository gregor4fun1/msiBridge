"""One-shot: write a single (byte, mode, rgb) to the hardware and exit.

Usage:
    python dotnet_single_write.py <byte_hex> <mode_int> <R> <G> <B>

Example:
    python dotnet_single_write.py 0x2A 1 0 255 0   # JARGB_V2_2 -> static green
"""
from __future__ import annotations

import os
import sys
import clr  # noqa: F401
from System import Activator, AppDomain, Byte, UInt16
from System.Reflection import Assembly

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
SEARCH_PATHS = [r for r, _d, _f in os.walk(MSI_CENTER_DIR)]


def _resolve(_s, args):
    name = args.Name.split(",")[0]
    for d in SEARCH_PATHS:
        for ext in (".dll", ".exe"):
            p = os.path.join(d, name + ext)
            if os.path.isfile(p):
                try:
                    return Assembly.LoadFrom(p)
                except Exception:
                    pass
    return None


AppDomain.CurrentDomain.AssemblyResolve += _resolve

Assembly.LoadFrom(os.path.join(MSI_CENTER_DIR, "CS_CommonAPI.dll"))
asm = Assembly.LoadFrom(os.path.join(MSI_CENTER_DIR, "Mystic Light",
                                     "MysticLight_AllDevice.dll"))
T = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
inst = Activator.CreateInstance(T)
assert T.GetMethod("Init").Invoke(inst, [UInt16(0x7D93)])

area = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x2A
mode = int(sys.argv[2]) if len(sys.argv) > 2 else 1
r = int(sys.argv[3]) if len(sys.argv) > 3 else 0
g = int(sys.argv[4]) if len(sys.argv) > 4 else 255
b = int(sys.argv[5]) if len(sys.argv) > 5 else 0

print(f"Writing byte=0x{area:02X} mode={mode} rgb=({r},{g},{b}) cs=1 br=10 sp=1")

T.GetMethod("Set_ColorSetting").Invoke(inst, [Byte(area),
    Byte(r), Byte(g), Byte(b), Byte(r), Byte(g), Byte(b)])
T.GetMethod("Set_StyleSetting").Invoke(inst, [Byte(area), Byte(mode),
    Byte(1), Byte(10), Byte(1)])
ok = T.GetMethod("Set_SendLedSetting").Invoke(inst, [False])
print(f"Commit -> {bool(ok)}")

rc = inst.Get_ColorSetting(Byte(area), Byte(0), Byte(0), Byte(0),
                           Byte(0), Byte(0), Byte(0))
rs = inst.Get_StyleSetting(Byte(area), Byte(0), Byte(0), Byte(0), Byte(0))
print(f"Readback color={tuple(int(x) for x in rc)} style={tuple(int(x) for x in rs)}")

T.GetMethod("CloseDevice").Invoke(inst, [])

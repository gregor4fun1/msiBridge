"""Set a known mode+color on a single byte, then immediately Get_* it back.

If Set succeeds but Get returns different values, the DLL is doing some
translation we don't understand (e.g. JARGB strips reject NoAnimation and
fall back to Rainbow). If Get returns matching values but LEDs still
show rainbow, the issue is elsewhere (service overwriting, etc).
"""
from __future__ import annotations

import os
import sys
import time
import clr  # noqa: F401
from System import Activator, AppDomain, Byte, UInt16
from System.Reflection import Assembly, BindingFlags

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

asm_cs = Assembly.LoadFrom(os.path.join(MSI_CENTER_DIR, "CS_CommonAPI.dll"))
asm = Assembly.LoadFrom(os.path.join(MSI_CENTER_DIR, "Mystic Light",
                                     "MysticLight_AllDevice.dll"))
T = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
inst = Activator.CreateInstance(T)

# Connect
ok = T.GetMethod("Init").Invoke(inst, [UInt16(0x7D93)])
print(f"Init(0x7D93) -> {ok}")

# Test plan: try a few (byte, mode) combinations, set+commit, read back
TESTS = [
    # (byte, friendly,   mode_int, mode_name)
    (0x01, "JRGB1",       1, "NoAnimation"),
    (0x54, "PCH(0x54)",   1, "NoAnimation"),
    (0x1F, "JRAINBOW1",   1, "NoAnimation"),
    (0x1F, "JRAINBOW1",   5, "Lighting"),
    (0x1F, "JRAINBOW1",   0, "Disable"),
]

set_color = T.GetMethod("Set_ColorSetting")
set_style = T.GetMethod("Set_StyleSetting")
send = T.GetMethod("Set_SendLedSetting")

for area, name, mode_int, mode_name in TESTS:
    R, G, B = 255, 64, 16  # distinct, easy to spot
    set_color.Invoke(inst, [Byte(area),
                            Byte(R), Byte(G), Byte(B),
                            Byte(R), Byte(G), Byte(B)])
    # Set_StyleSetting(area, mode, speed=1, brightness=10, color_selection=1)
    set_style.Invoke(inst, [Byte(area), Byte(mode_int), Byte(1), Byte(10), Byte(1)])
    ok = send.Invoke(inst, [False])

    # Now read back via the instance methods (these have ref/out params)
    rc = inst.Get_ColorSetting(Byte(area), Byte(0), Byte(0), Byte(0),
                               Byte(0), Byte(0), Byte(0))
    rs = inst.Get_StyleSetting(Byte(area), Byte(0), Byte(0), Byte(0), Byte(0))

    print(
        f"\n  byte=0x{area:02X} ({name}) sent mode={mode_int}({mode_name}) rgb=({R},{G},{B})"
        f"  -> commit={bool(ok)}"
        f"\n    Get_Color  : {tuple(int(x) for x in rc)}"
        f"\n    Get_Style  : {tuple(int(x) for x in rs)}  "
        f"(LightingMode, Speed, Brightness, ColorSelection)"
    )

# Try also explicit RainbowColor (color_selection=0) vs UserDefined (1) to
# see whether ColorSelection toggles behavior here.
print("\n\n--- Same byte 0x1F, mode=NoAnimation, ColorSelection 0 vs 1 ---")
for cs in (0, 1):
    set_color.Invoke(inst, [Byte(0x1F), Byte(0xFF), Byte(0), Byte(0),
                            Byte(0xFF), Byte(0), Byte(0)])
    set_style.Invoke(inst, [Byte(0x1F), Byte(1), Byte(1), Byte(10), Byte(cs)])
    ok = send.Invoke(inst, [False])
    rs = inst.Get_StyleSetting(Byte(0x1F), Byte(0), Byte(0), Byte(0), Byte(0))
    print(f"  ColorSelection={cs} -> commit={bool(ok)} Style={tuple(int(x) for x in rs)}")
    time.sleep(0.5)

T.GetMethod("CloseDevice").Invoke(inst, [])
print("\nClosed.")

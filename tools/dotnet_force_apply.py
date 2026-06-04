"""Try harder to push a static colour to byte 0x2A (JARGB_V2_2):
  - call Set_LEDGlobal(true) first (master switch on)
  - try Set_SendLedSetting with True (persist) vs False (volatile)
  - try writing the same setting twice (some firmwares debounce)
"""
from __future__ import annotations

import os
import time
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

area = 0x2A

print("\n--- Step 1: Set_LEDGlobal(True) ---")
ok = T.GetMethod("Set_LEDGlobal").Invoke(inst, [True])
print(f"Set_LEDGlobal(True) -> {ok}")
ok = T.GetMethod("Set_SendLedSetting").Invoke(inst, [True])
print(f"Set_SendLedSetting(True) -> {ok}")
time.sleep(0.5)

print("\n--- Step 2: NoAnimation + pure blue, commit with Save=True ---")
T.GetMethod("Set_ColorSetting").Invoke(inst, [Byte(area),
    Byte(0), Byte(0), Byte(255), Byte(0), Byte(0), Byte(255)])
T.GetMethod("Set_StyleSetting").Invoke(inst, [Byte(area), Byte(1),
    Byte(1), Byte(10), Byte(1)])
ok = T.GetMethod("Set_SendLedSetting").Invoke(inst, [True])
print(f"commit(True) -> {ok}")
time.sleep(2)

print("\n--- Step 3: Same setting once more (some firmwares debounce) ---")
T.GetMethod("Set_ColorSetting").Invoke(inst, [Byte(area),
    Byte(0), Byte(0), Byte(255), Byte(0), Byte(0), Byte(255)])
T.GetMethod("Set_StyleSetting").Invoke(inst, [Byte(area), Byte(1),
    Byte(1), Byte(10), Byte(1)])
ok = T.GetMethod("Set_SendLedSetting").Invoke(inst, [True])
print(f"second commit -> {ok}")
time.sleep(1)

print("\n--- Step 4: Try mode=Lighting (5) instead of NoAnimation ---")
T.GetMethod("Set_ColorSetting").Invoke(inst, [Byte(area),
    Byte(255), Byte(0), Byte(0), Byte(255), Byte(0), Byte(0)])
T.GetMethod("Set_StyleSetting").Invoke(inst, [Byte(area), Byte(5),
    Byte(1), Byte(10), Byte(1)])
ok = T.GetMethod("Set_SendLedSetting").Invoke(inst, [True])
print(f"Lighting+red commit -> {ok}")
time.sleep(2)

print("\n--- Step 5: Disable (mode=0) ---")
T.GetMethod("Set_StyleSetting").Invoke(inst, [Byte(area), Byte(0),
    Byte(1), Byte(10), Byte(1)])
ok = T.GetMethod("Set_SendLedSetting").Invoke(inst, [True])
print(f"Disable commit -> {ok}")
time.sleep(2)

# Final readback
rc = inst.Get_ColorSetting(Byte(area), Byte(0), Byte(0), Byte(0),
                           Byte(0), Byte(0), Byte(0))
rs = inst.Get_StyleSetting(Byte(area), Byte(0), Byte(0), Byte(0), Byte(0))
print(f"\nFinal readback color={tuple(int(x) for x in rc)} style={tuple(int(x) for x in rs)}")

T.GetMethod("CloseDevice").Invoke(inst, [])

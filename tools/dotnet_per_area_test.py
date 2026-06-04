"""Test per-area control: pick one specific area and try Set_StyleSetting +
Set_ColorSetting on it to see which physical header it actually maps to.

Usage:  python dotnet_per_area_test.py <hex_area>  [r g b]
Example: python dotnet_per_area_test.py 0x01 255 0 0   (light JRGB1 red)
"""
from __future__ import annotations

import sys
import clr
from System import Activator, AppDomain, Byte, UInt16
from System.Reflection import Assembly

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"


def _on_resolve(_s, args):
    name = args.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try:
                return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except Exception:
                pass
    return None


AppDomain.CurrentDomain.AssemblyResolve += _on_resolve


def main():
    area = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x01
    r, g, b = (int(x) for x in (sys.argv[2:5] if len(sys.argv) >= 5 else (255, 0, 0)))

    Assembly.LoadFrom(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    asm = Assembly.LoadFrom(rf"{ML_DIR}\MysticLight_AllDevice.dll")
    led_t = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
    instance = Activator.CreateInstance(led_t)

    if not led_t.GetMethod("IsDeviceConnect").Invoke(None, [UInt16(0x7D93)]):
        print("no device")
        return
    led_t.GetMethod("Init").Invoke(instance, [UInt16(0x7D93)])

    # Constants from probing:
    #   LightingMode.NoAnimation = 1
    #   Speed.Medium = 1
    #   Brightness.Level_100 = 10
    #   ColorSelection.UserDefined = 1
    print(f"Setting area 0x{area:02X} -> rgb=({r},{g},{b}) static")

    # 1) Set color (R1=R2 for static)
    led_t.GetMethod("Set_ColorSetting").Invoke(
        instance,
        [Byte(area), Byte(r), Byte(g), Byte(b), Byte(r), Byte(g), Byte(b)],
    )
    # 2) Set style (NoAnimation=1, Medium=1, Level_100=10, UserDefined=1)
    led_t.GetMethod("Set_StyleSetting").Invoke(
        instance,
        [Byte(area), Byte(1), Byte(1), Byte(10), Byte(1)],
    )
    # 3) Commit
    ok = led_t.GetMethod("Set_SendLedSetting").Invoke(instance, [False])
    print(f"commit: {ok}")
    led_t.GetMethod("CloseDevice").Invoke(instance, [])


if __name__ == "__main__":
    main()

"""Interactive area-discovery probe.

Lights each candidate non-JRGB / non-JRAINBOW area in sequence with a
distinctive colour. Watch the board and note which physical LED zone
changed colour for each step.

For MS-7D93 we already know:
  JRGB1       = 0x01   (12V RGB header)
  JARGB_V2_1  = 0x1F   (5V ARGB header 1, was JRAINBOW1)
  JARGB_V2_2  = 0x2A   (5V ARGB header 2, was JRAINBOW2)

We need to find the byte value for "PCH" and "Audio Line" — these are
onboard LEDs (not header outputs), so they're somewhere in the
OnboardLED / OnBoardLED1-10 / JPIPE1-3 enum values.
"""
from __future__ import annotations

import time
import clr
from System import Activator, AppDomain, Byte, UInt16
from System.Reflection import Assembly

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"

CANDIDATES = [
    (0x4A, "OnboardLED"),
    (0x0B, "JPIPE1"),
    (0x15, "JPIPE2"),
    (0x54, "OnBoardLED1 / JPIPE3"),
    (0x5E, "OnBoardLED2"),
    (0x68, "OnBoardLED3"),
    (0x72, "OnBoardLED4"),
    (0x7C, "OnBoardLED5 / JAF1"),
    (0x86, "OnBoardLED6"),
    (0x90, "OnBoardLED7"),
    (0x9A, "OnBoardLED8"),
    (0xA4, "OnBoardLED9"),
    (0xAE, "OnBoardLED10 / JRGB2"),
]


def _r(_s, a):
    name = a.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try: return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except Exception: pass
    return None
AppDomain.CurrentDomain.AssemblyResolve += _r


def main():
    Assembly.LoadFrom(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    asm = Assembly.LoadFrom(rf"{ML_DIR}\MysticLight_AllDevice.dll")
    led_t = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
    instance = Activator.CreateInstance(led_t)

    if not led_t.GetMethod("IsDeviceConnect").Invoke(None, [UInt16(0x7D93)]):
        print("no device (MSI Center vermutlich offen)")
        return
    led_t.GetMethod("Init").Invoke(instance, [UInt16(0x7D93)])

    set_color = led_t.GetMethod("Set_ColorSetting")
    set_style = led_t.GetMethod("Set_StyleSetting")
    commit = led_t.GetMethod("Set_SendLedSetting")

    # First reset everything to dark
    print("\nReset alle Areas auf SCHWARZ...")
    for area_val, _ in CANDIDATES + [(0x01, "JRGB1"), (0x1F, "JARGB_V2_1"), (0x2A, "JARGB_V2_2")]:
        set_color.Invoke(instance, [Byte(area_val), Byte(0), Byte(0), Byte(0),
                                     Byte(0), Byte(0), Byte(0)])
        set_style.Invoke(instance, [Byte(area_val), Byte(1), Byte(1), Byte(10), Byte(1)])
    commit.Invoke(instance, [False])
    time.sleep(2)

    print("\n>>> Schau jetzt aufs Board. Wir gehen jede Kandidaten-Area durch.")
    print(">>> Pro Schritt wird die Area auf HELLGRUEN gesetzt, alle anderen schwarz.")
    print(">>> Notiere dir was wo aufleuchtet.\n")
    input("Druecke ENTER zum Start...")

    for area_val, name in CANDIDATES:
        print(f"\n>>> Schritt {name:30s} (0x{area_val:02X}) ist jetzt GRUEN — was sieht du?")
        # All dark first
        for v, _ in CANDIDATES + [(0x01, "JRGB1"), (0x1F, "JARGB_V2_1"), (0x2A, "JARGB_V2_2")]:
            set_color.Invoke(instance, [Byte(v), Byte(0), Byte(0), Byte(0),
                                          Byte(0), Byte(0), Byte(0)])
            set_style.Invoke(instance, [Byte(v), Byte(1), Byte(1), Byte(10), Byte(1)])
        # This one green
        set_color.Invoke(instance, [Byte(area_val), Byte(0), Byte(255), Byte(0),
                                      Byte(0), Byte(255), Byte(0)])
        set_style.Invoke(instance, [Byte(area_val), Byte(1), Byte(1), Byte(10), Byte(1)])
        commit.Invoke(instance, [False])
        input("  (ENTER fuer naechste Area, oder Ctrl+C zum Abbruch)  ")

    # Final cleanup: white static
    print("\nFertig — setze alles zurueck auf WEISS")
    for v, _ in CANDIDATES + [(0x01, "JRGB1"), (0x1F, "JARGB_V2_1"), (0x2A, "JARGB_V2_2")]:
        set_color.Invoke(instance, [Byte(v), Byte(255), Byte(255), Byte(255),
                                      Byte(255), Byte(255), Byte(255)])
        set_style.Invoke(instance, [Byte(v), Byte(1), Byte(1), Byte(10), Byte(1)])
    commit.Invoke(instance, [False])
    led_t.GetMethod("CloseDevice").Invoke(instance, [])


if __name__ == "__main__":
    main()

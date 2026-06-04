"""Read the current colour of every candidate area byte and match it
to the unique colour the user set per area in MSI Center.

Mapping:
  Red     (255,  0,  0) -> PCH
  Green   (  0,255,  0) -> Audio Line
  Blue    (  0,  0,255) -> JRGB1
  Magenta (255,  0,255) -> JARGB_V2_1
  Yellow  (255,255,  0) -> JARGB_V2_2
"""
from __future__ import annotations

import clr
from System import Activator, AppDomain, Byte, UInt16
from System.Reflection import Assembly

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"


def _r(_s, a):
    name = a.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try: return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except Exception: pass
    return None
AppDomain.CurrentDomain.AssemblyResolve += _r


CANDIDATES = [
    (0x01, "JRGB1"),
    (0x0B, "JPIPE1"),
    (0x15, "JPIPE2"),
    (0x1F, "JRAINBOW1"),
    (0x2A, "JRAINBOW2"),
    (0x35, "JCORSAIR"),
    (0x40, "JCORSAIR_OuterLL120"),
    (0x4A, "OnboardLED"),
    (0x54, "JPIPE3"),
    (0x5E, "OnBoardLED2"),
    (0x68, "OnBoardLED3"),
    (0x72, "OnBoardLED4"),
    (0x7C, "JAF1"),
    (0x86, "OnBoardLED6"),
    (0x90, "OnBoardLED7"),
    (0x9A, "OnBoardLED8"),
    (0xA4, "OnBoardLED9"),
    (0xAE, "JRGB2"),
]

EXPECTED = {
    (255,   0,   0): "PCH",
    (  0, 255,   0): "Audio Line",
    (  0,   0, 255): "JRGB1",
    (255,   0, 255): "JARGB_V2_1",
    (255, 255,   0): "JARGB_V2_2",
}


def main():
    Assembly.LoadFrom(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
    asm = Assembly.LoadFrom(rf"{ML_DIR}\MysticLight_AllDevice.dll")

    led_t = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
    instance = Activator.CreateInstance(led_t)

    if not led_t.GetMethod("IsDeviceConnect").Invoke(None, [UInt16(0x7D93)]):
        print("kein device (MSI Center evtl. noch offen?)")
        return
    led_t.GetMethod("Init").Invoke(instance, [UInt16(0x7D93)])
    led_t.GetMethod("Get_CurrentLedSetting").Invoke(instance, [])

    print(f"{'Byte':6s} {'Internal Name':25s} {'RGB1':15s} {'RGB2':15s} {'Match':s}")
    print("-" * 80)
    matches = {}
    for byte, name in CANDIDATES:
        try:
            r1, g1, b1, r2, g2, b2 = instance.Get_ColorSetting(
                Byte(byte), Byte(0), Byte(0), Byte(0), Byte(0), Byte(0), Byte(0)
            )
            r1, g1, b1, r2, g2, b2 = (int(x) for x in (r1, g1, b1, r2, g2, b2))
            label = EXPECTED.get((r1, g1, b1), "")
            mark = f" <-- {label}" if label else ""
            print(f"0x{byte:02X}   {name:25s} ({r1:3d},{g1:3d},{b1:3d}) ({r2:3d},{g2:3d},{b2:3d}){mark}")
            if label:
                matches[label] = (byte, name)
        except Exception as e:
            print(f"0x{byte:02X}   {name:25s} ERR: {e}")

    print("\n=== Resolved mapping ===")
    for label in ("PCH", "Audio Line", "JRGB1", "JARGB_V2_1", "JARGB_V2_2"):
        if label in matches:
            byte, name = matches[label]
            print(f"  {label:15s} -> byte 0x{byte:02X}  (was internal {name})")
        else:
            print(f"  {label:15s} -> NOT FOUND")

    led_t.GetMethod("CloseDevice").Invoke(instance, [])


if __name__ == "__main__":
    main()

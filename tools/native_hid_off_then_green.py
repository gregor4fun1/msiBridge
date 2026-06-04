r"""Visual test: turn ALL LEDs off for 5 seconds, then ALL green.

Confirms we can drive every area independently from 64-bit Python via
hidapi, with Combine/Sync bits cleared. No MSI runtime required.
"""
from __future__ import annotations

import sys
import time

import msi_bridge.sdk  # noqa: F401  (DLL search path for hidapi)
import hid

VID, PID = 0x1462, 0x7D93

# All area offsets (Enum_LEDArea) for MS-7D93
ALL_AREAS = [
    0x01,  # JRGB1
    0x0B,  # JPIPE1
    0x15,  # JPIPE2
    0x1F,  # JRAINBOW1
    0x2A,  # JRAINBOW2  (= JARGB_V2_2)
    0x35,  # JCORSAIR
    0x40,  # JCORSAIR_OuterLL120
    0x4A,  # OnboardLED
    0x54,  # OnBoardLED1 / JPIPE3
    0x5E,  # OnBoardLED2
    0x68,  # OnBoardLED3
    0x72,  # OnBoardLED4
    0x7C,  # OnBoardLED5 / JAF1
    0x86,  # OnBoardLED6
    0x90,  # OnBoardLED7
    0x9A,  # OnBoardLED8
    0xA4,  # OnBoardLED9
    0xAE,  # OnBoardLED10 / JRGB2
]


def build(mode: int, r: int, g: int, b: int) -> bytes:
    """185-byte buffer: every area set to (mode, r, g, b) with Combine/Sync OFF."""
    buf = bytearray(185)
    buf[0] = 0x52  # Report ID
    style = ((10 & 0x1F) << 2) | (1 & 0x03)   # brightness 10, speed 1 -> 0x29
    for a in ALL_AREAS:
        buf[a + 0] = mode
        buf[a + 1] = r
        buf[a + 2] = g
        buf[a + 3] = b
        buf[a + 4] = style
        buf[a + 5] = r
        buf[a + 6] = g
        buf[a + 7] = b
        buf[a + 8] = 0x80   # ColorSel UserDefined, other bits cleared
    # JRAINBOW1/2 LED counts (firmware uses these to drive the strips)
    buf[41] = 0x14  # 20 LEDs default
    buf[52] = 0x14
    # JCORSAIR device-config bytes (avoid LK2's clamp resetting them)
    buf[61] = 0x82
    buf[62] = 0x4C
    buf[63] = 0x0A
    # OnboardLED's special bytes: ensure CombineJRGB OFF (style bit7=0), and
    # all OnboardSync + CombineJ* OFF in [82] / [83].
    buf[78] = style          # bit7=0 -> CombineJRGB OFF
    buf[82] = 0x80           # bits0..5 OFF, bit7 ColorSel=UserDefined
    buf[83] = 0x00
    buf[184] = 0             # Save=false
    return bytes(buf)


def main() -> int:
    devs = list(hid.enumerate(VID, PID))
    if not devs:
        print("MSI HID not found.", file=sys.stderr); return 2
    h = hid.Device(path=devs[0]["path"])
    try:
        print("All LEDs -> OFF (Disable, black)")
        h.send_feature_report(build(mode=0, r=0, g=0, b=0))
        for s in range(5, 0, -1):
            print(f"  {s}...", end=" ", flush=True)
            time.sleep(1)
        print()
        print("All LEDs -> STATIC GREEN")
        h.send_feature_report(build(mode=1, r=0, g=255, b=0))
        print("Hold green. Press Ctrl+C to exit.")
        while True:
            time.sleep(1)
    finally:
        h.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nstopped.")

r"""PoC — turn JARGB_V2_2 (JRAINBOW2, Enum_LEDArea offset 0x2A=42) statically
green from stock 64-bit Python via direct USB-HID. No MSI runtime required.

Validates the wire-protocol reference at
``docs/superpowers/notes/2026-06-04-wire-protocol.md`` end-to-end.

Run order:
    1. Stop MSI services (elevated PowerShell):
       Stop-Service MSI_Center_Service -Force
       Stop-Service Mystic_Light_Service -Force
       Stop-Process -Name DCv2,LEDKeeper2,MSI.CentralServer,MSI.TerminalServer `
           -Force -ErrorAction SilentlyContinue
    2. .\.venv\Scripts\python.exe tools\native_hid_poc.py
    3. Look at the JARGB_V2_2 strip header — should be solid green.
"""
from __future__ import annotations

import sys

import msi_bridge.sdk  # noqa: F401  (sets up hidapi.dll search path on Windows)
import hid

VID = 0x1462
PID = 0x7D93

# 185-byte SDK default FeatureData, verbatim from MysticLight_AllDevice's
# MSI_7B10Led (decomp lines 388..408). See
# docs/superpowers/notes/2026-06-04-decomp-call-trace.md > "Buffer initializer".
FEATURE_DATA_DEFAULT: bytes = bytes([
    # [0]=ReportID, [1..9]=JRGB1, [10] gap, [11..19]=JPIPE1
    0x52, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    0x00, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    # [20]=JPIPE1 cycle, [21..29]=JPIPE2
    0x03, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    # [30]=JPIPE2 cycle, [31..39]=JRAINBOW1
    0x03, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    # [40] gap, [41]=JRAINBOW1 LED count, [42..49]=JRAINBOW2 (partial)
    0x00, 0x14, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00,
    # [50]=JRAINBOW2 colorSel, [51] gap, [52]=JRAINBOW2 LED count, [53..59]=JCORSAIR
    0x80, 0x00, 0x14, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF,
    # [60..63]=JCORSAIR rest (incl. quantity/LEDNum), [64..69]=JCORSAIR_OuterLL120
    0x00, 0x82, 0x4C, 0x0A, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00,
    # [70..72]=JCORSAIR_OuterLL120 rest, [73] gap, [74..79]=OnboardLED
    0xFF, 0x00, 0x80, 0x00, 0x1A, 0xFF, 0x00, 0x00, 0xA8, 0x00,
    # [80..82]=OnboardLED rest, [83]=Combine flags JPIPE3/JAF1, [84..89]=OnBoardLED1
    0xFF, 0x00, 0xBF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    # [90..99] = trailing OnBoardLED1 + gap + OnBoardLED2 start
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    # [100..183] all-zero (OnBoardLED2..10 inert in SDK default)
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00,
    # [184] Save flag (0=volatile, 1=NVRAM)
    0x00,
])
assert len(FEATURE_DATA_DEFAULT) == 185
assert FEATURE_DATA_DEFAULT[0] == 0x52


def patch_style(buf: bytearray, area: int, mode: int, speed: int,
                brightness: int, color_selection: int) -> None:
    """Mirror Set_StyleSetting semantics: preserve [area+4] bit 7, only toggle
    bit 7 of [area+8] (other bits of those packed bytes are device-flag turf)."""
    buf[area] = mode & 0xFF
    style = (buf[area + 4] & 0x80) | ((brightness & 0x1F) << 2) | (speed & 0x03)
    buf[area + 4] = style
    if color_selection:
        buf[area + 8] |= 0x80
    else:
        buf[area + 8] &= 0x7F


def patch_color(buf: bytearray, area: int,
                c1_r: int, c1_g: int, c1_b: int,
                c2_r: int, c2_g: int, c2_b: int) -> None:
    buf[area + 1] = c1_r & 0xFF
    buf[area + 2] = c1_g & 0xFF
    buf[area + 3] = c1_b & 0xFF
    buf[area + 5] = c2_r & 0xFF
    buf[area + 6] = c2_g & 0xFF
    buf[area + 7] = c2_b & 0xFF


def main() -> int:
    devs = list(hid.enumerate(VID, PID))
    if not devs:
        print(f"No HID at VID=0x{VID:04X} PID=0x{PID:04X}.", file=sys.stderr)
        print("Is MSI_Center_Service / Mystic_Light_Service stopped?", file=sys.stderr)
        return 2
    print(f"Found {len(devs)} interface(s); opening path={devs[0]['path']!r}")
    try:
        h = hid.Device(path=devs[0]["path"])
    except Exception as e:
        print(f"Open failed ({type(e).__name__}): {e}", file=sys.stderr)
        print("Likely cause: an MSI service still holds the handle.", file=sys.stderr)
        return 3

    AREA_JRAINBOW2 = 0x2A
    buf = bytearray(FEATURE_DATA_DEFAULT)
    patch_style(buf, AREA_JRAINBOW2, mode=1, speed=1, brightness=10, color_selection=1)
    patch_color(buf, AREA_JRAINBOW2, 0, 255, 0, 0, 255, 0)
    # CRITICAL: clear OnboardLED's Combine/Sync bits so JARGB_V2_2 isn't
    # echoed from OnboardLED's Rainbow. See
    # docs/superpowers/notes/2026-06-04-ledkeeper2-apply-sequence.md.
    buf[78] &= 0x7F   # clear CombineJRGB (bit7 of OnboardLED style byte)
    buf[82] = 0x80    # OnboardSync + all 5x CombineJ* OFF, keep ColorSel=UserDefined
    buf[83] = 0x00    # CombineJPIPE3 OFF, CombineJAF1 OFF
    buf[184] = 0      # volatile
    assert len(buf) == 185 and buf[0] == 0x52

    try:
        n = h.send_feature_report(bytes(buf))
    finally:
        h.close()
    print(f"send_feature_report wrote {n} bytes (expected 185).")
    print("Look at JARGB_V2_2 (the second ARGB strip header) — should be SOLID GREEN.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

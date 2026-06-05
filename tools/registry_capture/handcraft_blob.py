r"""Hand-craft a SettingData blob change and ask MSI Center / LEDKeeper2
to apply it.

Strategy: read the current SettingData (already-valid blob describing
the user's actual hardware), find the device entry that matches the
requested target, patch only its RGB fields, write back, then set
ML_UI_Apply=True to trigger LEDKeeper2.

Usage:
    handcraft_blob.py mainboard PCH         255 0 255
    handcraft_blob.py mainboard "Audio Line" 0 255 255
    handcraft_blob.py mainboard JARGB_V2_2  255 128 0
    handcraft_blob.py ram       *           0 255 128
    handcraft_blob.py gpu       *           128 0 255

For RAM and GPU the "name" argument can be ``*`` to mean "the first
entry of that device class" -- the user has only one of each anyway.

Documented in:
    docs/superpowers/notes/2026-06-05-msi-center-settingdata-format.md
"""
from __future__ import annotations

import argparse
import sys
import time
import winreg

REG_PATH = r"SOFTWARE\WOW6432Node\MSI\MSI Center\Component\Mystic Light\LED"
REG_ROOT = winreg.HKEY_LOCAL_MACHINE
ACCESS = winreg.KEY_READ | winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY

# device-class type-code prefix per CLI device argument
PREFIX = {"mainboard": "M", "ram": "T", "gpu": "V"}


def read_setting_data() -> str:
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
        v, t = winreg.QueryValueEx(k, "SettingData")
        if t != winreg.REG_SZ:
            raise RuntimeError(f"SettingData has unexpected type {t}, expected REG_SZ")
        return str(v)


def patch_rgb(blob: str, device_class: str, name: str, r: int, g: int, b: int) -> str:
    """Find the device entry whose first field starts with PREFIX[device_class]
    and whose UI-name field matches, then rewrite its R/G/B fields.

    For Mainboard the name is the UI label (PCH, Audio Line, etc.) at
    field index 2. For GPU and RAM the matching field is field 2 or 3
    (display-name); we accept "*" to take the first entry of that
    device class.
    """
    prefix = PREFIX[device_class]
    entries = blob.split("|")
    found = -1
    for idx, entry in enumerate(entries):
        f = entry.split(",")
        if not f or not f[0].startswith(prefix):
            continue
        if device_class == "mainboard":
            if len(f) < 3 or f[2] != name:
                continue
        elif name != "*":
            # match against field 2 OR field 3 (different schemas observed)
            if not (len(f) >= 3 and (f[2] == name or (len(f) >= 4 and f[3] == name))):
                continue
        found = idx
        break
    if found < 0:
        raise RuntimeError(
            f"No entry with prefix {prefix!r} and name {name!r} found in blob.\n"
            f"Blob entries: {[e.split(',')[0:4] for e in entries]}"
        )
    f = entries[found].split(",")
    # RGB live at field 5/6/7 for Mainboard, 5/6/7 for RAM, 5/6/7 for GPU
    # in the observed format. Same offsets across all three classes.
    if len(f) < 8:
        raise RuntimeError(
            f"Entry too short ({len(f)} fields): {entries[found]!r}"
        )
    f[5] = str(r & 0xFF)
    f[6] = str(g & 0xFF)
    f[7] = str(b & 0xFF)
    entries[found] = ",".join(f)
    return "|".join(entries)


def write_and_trigger(blob: str, timeout_s: float = 5.0) -> bool:
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, ACCESS) as k:
        winreg.SetValueEx(k, "SettingData", 0, winreg.REG_SZ, blob)
        winreg.SetValueEx(k, "ML_UI_Apply", 0, winreg.REG_SZ, "True")
    print(f"wrote SettingData ({len(blob)} chars) and ML_UI_Apply=True; "
          f"waiting up to {timeout_s}s for LEDKeeper2...")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with winreg.OpenKey(REG_ROOT, REG_PATH, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as rk:
            try:
                val, _ = winreg.QueryValueEx(rk, "ML_UI_Apply")
            except FileNotFoundError:
                val = None
        if val != "True":
            print(f"LEDKeeper2 picked it up (ML_UI_Apply -> {val!r}).")
            return True
        time.sleep(0.05)
    print("TIMEOUT: ML_UI_Apply still True. Is MSI Center running?")
    return False


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("device", choices=tuple(PREFIX))
    p.add_argument("name", help="UI name for mainboard areas; '*' for the first ram/gpu entry")
    p.add_argument("r", type=int)
    p.add_argument("g", type=int)
    p.add_argument("b", type=int)
    args = p.parse_args()
    current = read_setting_data()
    patched = patch_rgb(current, args.device, args.name, args.r, args.g, args.b)
    print(f"--- before ---\n{current}\n")
    print(f"--- after  ---\n{patched}\n")
    ok = write_and_trigger(patched)
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())

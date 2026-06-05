r"""Tight-poll all *_Apply / *_Switch / *_CMD / ML_DATA / Festival / GlobalSwitch
values at the LED key and print every change. Used to catch transient
trigger writes that snapshot+diff misses.

Usage:
    poll_triggers.py [seconds]

Default 8 seconds. Click "Apply" in MSI Center during the poll window;
the tool will print each registry-value change with a timestamp.
"""
from __future__ import annotations

import sys
import time
import winreg

REG_PATH = r"SOFTWARE\WOW6432Node\MSI\MSI Center\Component\Mystic Light\LED"
REG_ROOT = winreg.HKEY_LOCAL_MACHINE

WATCH = [
    "ML_UI_Apply",
    "ML_UI_Switch",
    "ML_UI_ApplyProfile",
    "ML_UI_WaitSync",
    "ML_UI_PerKey_Refresh",
    "ML_CMD",
    "ML_DATA",
    "ML_Keeper_CMD_Apply",
    "Festival",
    "GlobalSwitch",
    "GlobalSwitchState",
    "Update_UI_Event",
    "ML_DATA_CurrentProfileIndex",
    "SyncMode",
    "SyncStatus",
    "MAG_AllSync",
    "Monitor_CMD",
    "Monitor_Data",
    "GRAXE66_CMD",
    "Ambi_request",
    "ResumeFromSuspend",
    "MB_DeviceSelectAll",
    "CurrentPartPage",
    "CurrentPartPageP1",
    "StartAllSync",
    "CMD",
    "Status",
    "Controller",
]


def read_values(names: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    with winreg.OpenKey(REG_ROOT, REG_PATH, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
        for n in names:
            try:
                v, _ = winreg.QueryValueEx(k, n)
                out[n] = repr(v)
            except FileNotFoundError:
                out[n] = "<absent>"
    return out


def main() -> int:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 8.0
    print(f"Polling {len(WATCH)} values for {seconds}s. Click Apply in MSI Center now.")
    prev = read_values(WATCH)
    for n in WATCH:
        print(f"  {n} = {prev[n]}")
    print()
    print("--- changes ---")
    t0 = time.monotonic()
    last_print_ms = 0.0
    while time.monotonic() - t0 < seconds:
        cur = read_values(WATCH)
        for n in WATCH:
            if cur[n] != prev[n]:
                ms = (time.monotonic() - t0) * 1000
                print(f"  +{ms:7.1f}ms  {n}: {prev[n]} -> {cur[n]}")
                prev[n] = cur[n]
        time.sleep(0.005)
    print()
    print("done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
